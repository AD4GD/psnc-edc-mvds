package com.psnc.connector.policy;

import com.psnc.connector.policy.functions.CredentialClaimConstraintFunction;
import com.psnc.connector.policy.functions.MembershipConstraintFunction;
import com.psnc.connector.policy.functions.ParticipantConstraintFunction;
import com.psnc.connector.policy.functions.TimeIntervalConstraintFunction;
import com.psnc.connector.policy.party.AssigneeValidator;
import org.eclipse.edc.connector.controlplane.catalog.spi.policy.CatalogPolicyContext;
import org.eclipse.edc.connector.controlplane.contract.spi.policy.ContractNegotiationPolicyContext;
import org.eclipse.edc.connector.controlplane.contract.spi.policy.TransferProcessPolicyContext;
import org.eclipse.edc.connector.policy.monitor.spi.PolicyMonitorContext;
import org.eclipse.edc.participant.spi.ParticipantAgentPolicyContext;
import org.eclipse.edc.policy.engine.spi.PolicyContext;
import org.eclipse.edc.policy.engine.spi.PolicyEngine;
import org.eclipse.edc.policy.engine.spi.RuleBindingRegistry;
import org.eclipse.edc.policy.model.Duty;
import org.eclipse.edc.policy.model.Permission;
import org.eclipse.edc.policy.model.Prohibition;
import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;

import java.time.Clock;
import java.util.List;
import java.util.stream.Stream;

import static com.psnc.connector.policy.PolicyVocabulary.DATAPROCESSOR_CREDENTIAL_TYPE;
import static com.psnc.connector.policy.PolicyVocabulary.DEFAULT_CREDENTIAL_CLAIMS_NAMESPACE;
import static com.psnc.connector.policy.PolicyVocabulary.LOCATION_KEYS;
import static com.psnc.connector.policy.PolicyVocabulary.MEMBERSHIP_CREDENTIAL_TYPE;
import static com.psnc.connector.policy.PolicyVocabulary.MEMBERSHIP_KEYS;
import static com.psnc.connector.policy.PolicyVocabulary.ODRL_USE_ACTION;
import static com.psnc.connector.policy.PolicyVocabulary.PARTICIPANT_KEYS;
import static com.psnc.connector.policy.PolicyVocabulary.PURPOSE_CLAIM;
import static com.psnc.connector.policy.PolicyVocabulary.PURPOSE_KEYS;
import static com.psnc.connector.policy.PolicyVocabulary.REGION_CLAIM;
import static com.psnc.connector.policy.PolicyVocabulary.TIME_INTERVAL_KEYS;
import static org.eclipse.edc.connector.controlplane.catalog.spi.policy.CatalogPolicyContext.CATALOG_SCOPE;
import static org.eclipse.edc.connector.controlplane.contract.spi.policy.ContractNegotiationPolicyContext.NEGOTIATION_SCOPE;
import static org.eclipse.edc.connector.controlplane.contract.spi.policy.TransferProcessPolicyContext.TRANSFER_SCOPE;
import static org.eclipse.edc.connector.policy.monitor.spi.PolicyMonitorContext.POLICY_MONITOR_SCOPE;

/**
 * Registers the dataspace's ODRL policy vocabulary ({@link PolicyVocabulary}) with the policy engine:
 * <ul>
 *     <li>in the <b>catalog</b> scope, so offers whose access policy the requesting participant does not
 *     satisfy are filtered from the DSP catalog;</li>
 *     <li>in the <b>contract negotiation</b> and <b>transfer process</b> scopes, so the same constraints are
 *     enforced when contracting and again when data starts to flow;</li>
 *     <li>the time constraint additionally in the <b>policy monitor</b> scope, so running transfers are
 *     terminated once they leave the permitted window.</li>
 * </ul>
 * All functions are registered for permissions, prohibitions and duties, and implement
 * {@code AtomicConstraintRuleFunction#validate}, so malformed policy definitions are rejected by the
 * Management API's policy validation instead of failing silently at evaluation time.
 * <p>
 * In the three participant scopes, {@link AssigneeValidator} additionally restricts a policy that names an ODRL
 * assignee to that participant; the {@code participant} constraint restricts a rule to several.
 */
@Extension(PsncPolicyFunctionsExtension.NAME)
public class PsncPolicyFunctionsExtension implements ServiceExtension {

    public static final String NAME = "PSNC Policy Functions";

    /** Namespace under which claims are looked up inside credential subjects of presented VCs. */
    public static final String CLAIMS_NAMESPACE_SETTING = "edc.policy.credential.claims.namespace";

    /**
     * When {@code true}, each constraint function emits a per-evaluation DEBUG line (the result of every
     * timeInterval/purpose/location/membership/participant check). Off by default, because the constraints are evaluated
     * on every catalog crawl and would otherwise flood the log.
     */
    public static final String EVALUATION_LOGGING_SETTING = "edc.policy.constraint.logging.enabled";

    private static final List<String> PARTICIPANT_SCOPES = List.of(CATALOG_SCOPE, NEGOTIATION_SCOPE, TRANSFER_SCOPE);

    @Inject
    private RuleBindingRegistry ruleBindingRegistry;
    @Inject
    private PolicyEngine policyEngine;
    @Inject
    private Monitor monitor;

    private boolean logEvaluations;

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public void initialize(ServiceExtensionContext context) {
        var claimsNamespace = context.getSetting(CLAIMS_NAMESPACE_SETTING, DEFAULT_CREDENTIAL_CLAIMS_NAMESPACE);
        logEvaluations = Boolean.parseBoolean(context.getSetting(EVALUATION_LOGGING_SETTING, "false"));
        var clock = Clock.systemUTC();

        // make rules with the "use" action and our leftOperands visible to the evaluator in every scope
        PARTICIPANT_SCOPES.forEach(scope -> {
            ruleBindingRegistry.bind(ODRL_USE_ACTION, scope);
            Stream.of(TIME_INTERVAL_KEYS, PURPOSE_KEYS, LOCATION_KEYS, MEMBERSHIP_KEYS, PARTICIPANT_KEYS)
                    .flatMap(List::stream)
                    .forEach(key -> ruleBindingRegistry.bind(key, scope));
        });
        ruleBindingRegistry.bind(ODRL_USE_ACTION, POLICY_MONITOR_SCOPE);
        TIME_INTERVAL_KEYS.forEach(key -> ruleBindingRegistry.bind(key, POLICY_MONITOR_SCOPE));

        registerParticipantFunctions(CatalogPolicyContext.class, claimsNamespace, clock);
        registerParticipantFunctions(ContractNegotiationPolicyContext.class, claimsNamespace, clock);
        registerParticipantFunctions(TransferProcessPolicyContext.class, claimsNamespace, clock);
        TIME_INTERVAL_KEYS.forEach(key -> registerTimeInterval(PolicyMonitorContext.class, key, clock));

        monitor.info("Registered policy constraints [timeInterval, purpose, location, membership, participant] and the assignee check for scopes %s; timeInterval also for '%s'"
                .formatted(PARTICIPANT_SCOPES, POLICY_MONITOR_SCOPE));
    }

    private <C extends ParticipantAgentPolicyContext> void registerParticipantFunctions(Class<C> contextType, String claimsNamespace, Clock clock) {
        policyEngine.registerPreValidator(contextType, new AssigneeValidator<>(monitor, logEvaluations));
        TIME_INTERVAL_KEYS.forEach(key -> registerTimeInterval(contextType, key, clock));
        PURPOSE_KEYS.forEach(key -> registerCredentialClaim(contextType, key, DATAPROCESSOR_CREDENTIAL_TYPE, claimsNamespace, PURPOSE_CLAIM));
        LOCATION_KEYS.forEach(key -> registerCredentialClaim(contextType, key, DATAPROCESSOR_CREDENTIAL_TYPE, claimsNamespace, REGION_CLAIM));
        MEMBERSHIP_KEYS.forEach(key -> registerMembership(contextType, key));
        PARTICIPANT_KEYS.forEach(key -> registerParticipant(contextType, key));
    }

    // The engine keys registrations on the concrete rule type, so each of Permission/Prohibition/Duty needs
    // its own registration; real instances (not method references) keep the functions' validate() reachable
    // for the Management API's policy validation.
    private <C extends ParticipantAgentPolicyContext> void registerCredentialClaim(Class<C> contextType, String key, String credentialType, String claimsNamespace, String claim) {
        policyEngine.registerFunction(contextType, Permission.class, key,
                new CredentialClaimConstraintFunction<>(credentialType, claimsNamespace, claim, monitor, logEvaluations));
        policyEngine.registerFunction(contextType, Prohibition.class, key,
                new CredentialClaimConstraintFunction<>(credentialType, claimsNamespace, claim, monitor, logEvaluations));
        policyEngine.registerFunction(contextType, Duty.class, key,
                new CredentialClaimConstraintFunction<>(credentialType, claimsNamespace, claim, monitor, logEvaluations));
    }

    private <C extends ParticipantAgentPolicyContext> void registerMembership(Class<C> contextType, String key) {
        policyEngine.registerFunction(contextType, Permission.class, key,
                new MembershipConstraintFunction<>(MEMBERSHIP_CREDENTIAL_TYPE, monitor, logEvaluations));
        policyEngine.registerFunction(contextType, Prohibition.class, key,
                new MembershipConstraintFunction<>(MEMBERSHIP_CREDENTIAL_TYPE, monitor, logEvaluations));
        policyEngine.registerFunction(contextType, Duty.class, key,
                new MembershipConstraintFunction<>(MEMBERSHIP_CREDENTIAL_TYPE, monitor, logEvaluations));
    }

    private <C extends ParticipantAgentPolicyContext> void registerParticipant(Class<C> contextType, String key) {
        policyEngine.registerFunction(contextType, Permission.class, key, new ParticipantConstraintFunction<>(monitor, logEvaluations));
        policyEngine.registerFunction(contextType, Prohibition.class, key, new ParticipantConstraintFunction<>(monitor, logEvaluations));
        policyEngine.registerFunction(contextType, Duty.class, key, new ParticipantConstraintFunction<>(monitor, logEvaluations));
    }

    private <C extends PolicyContext> void registerTimeInterval(Class<C> contextType, String key, Clock clock) {
        policyEngine.registerFunction(contextType, Permission.class, key, new TimeIntervalConstraintFunction<>(clock, monitor, logEvaluations));
        policyEngine.registerFunction(contextType, Prohibition.class, key, new TimeIntervalConstraintFunction<>(clock, monitor, logEvaluations));
        policyEngine.registerFunction(contextType, Duty.class, key, new TimeIntervalConstraintFunction<>(clock, monitor, logEvaluations));
    }
}
