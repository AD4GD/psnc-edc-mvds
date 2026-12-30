package com.psnc.connector.policy;

import com.psnc.connector.policy.functions.ClaimConstraintFunction;
import com.psnc.connector.policy.functions.CredentialClaimConstraintFunction;
import com.psnc.connector.policy.functions.CredentialTypeConstraintFunction;
import com.psnc.connector.policy.functions.LegalAdherenceConstraintFunction;
import com.psnc.connector.policy.functions.MembershipConstraintFunction;
import com.psnc.connector.policy.functions.ParticipantConstraintFunction;
import com.psnc.connector.policy.functions.RoleConstraintFunction;
import com.psnc.connector.policy.functions.TimeIntervalConstraintFunction;
import com.psnc.connector.policy.functions.UnavailableConstraintFunction;
import com.psnc.connector.policy.party.AssigneeValidator;
import com.psnc.connector.policy.vc.ClaimReference;
import org.eclipse.edc.connector.controlplane.catalog.spi.policy.CatalogPolicyContext;
import org.eclipse.edc.connector.controlplane.contract.spi.policy.ContractNegotiationPolicyContext;
import org.eclipse.edc.connector.controlplane.contract.spi.policy.TransferProcessPolicyContext;
import org.eclipse.edc.connector.policy.monitor.spi.PolicyMonitorContext;
import org.eclipse.edc.participant.spi.ParticipantAgentPolicyContext;
import org.eclipse.edc.policy.engine.spi.AtomicConstraintRuleFunction;
import org.eclipse.edc.policy.engine.spi.DynamicAtomicConstraintRuleFunction;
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
import pl.psnc.edc.dataspace.DataspaceTrust;

import java.time.Clock;
import java.util.List;
import java.util.Set;
import java.util.stream.Stream;

import static com.psnc.connector.policy.PolicyVocabulary.CREDENTIAL_KEYS;
import static com.psnc.connector.policy.PolicyVocabulary.DATA_ACCESS_LEVEL_KEYS;
import static com.psnc.connector.policy.PolicyVocabulary.DATAPROCESSOR_CREDENTIAL_TYPE;
import static com.psnc.connector.policy.PolicyVocabulary.DEFAULT_CREDENTIAL_CLAIMS_NAMESPACE;
import static com.psnc.connector.policy.PolicyVocabulary.LEGAL_ADHERENCE_KEYS;
import static com.psnc.connector.policy.PolicyVocabulary.LEVEL_CLAIM;
import static com.psnc.connector.policy.PolicyVocabulary.LOCATION_KEYS;
import static com.psnc.connector.policy.PolicyVocabulary.MEMBERSHIP_KEYS;
import static com.psnc.connector.policy.PolicyVocabulary.ODRL_USE_ACTION;
import static com.psnc.connector.policy.PolicyVocabulary.PARTICIPANT_KEYS;
import static com.psnc.connector.policy.PolicyVocabulary.PURPOSE_CLAIM;
import static com.psnc.connector.policy.PolicyVocabulary.PURPOSE_KEYS;
import static com.psnc.connector.policy.PolicyVocabulary.REGION_CLAIM;
import static com.psnc.connector.policy.PolicyVocabulary.ROLE_KEYS;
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
 * Which credential carries each concept depends on {@link CredentialProfile}. A concept the profile cannot
 * evaluate is bound to a function that rejects it at save and fails closed at evaluation.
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
    private static final List<List<String>> ALL_KEYS = List.of(
            TIME_INTERVAL_KEYS, PURPOSE_KEYS, LOCATION_KEYS, MEMBERSHIP_KEYS, PARTICIPANT_KEYS,
            CREDENTIAL_KEYS, ROLE_KEYS, LEGAL_ADHERENCE_KEYS, DATA_ACCESS_LEVEL_KEYS);

    @Inject
    private RuleBindingRegistry ruleBindingRegistry;
    @Inject
    private PolicyEngine policyEngine;
    @Inject
    private Monitor monitor;
    @Inject
    private DataspaceTrust dataspaceTrust;

    private boolean logEvaluations;

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public void initialize(ServiceExtensionContext context) {
        var claimsNamespace = context.getSetting(CLAIMS_NAMESPACE_SETTING, DEFAULT_CREDENTIAL_CLAIMS_NAMESPACE);
        logEvaluations = Boolean.parseBoolean(context.getSetting(EVALUATION_LOGGING_SETTING, "false"));
        var profile = CredentialProfile.from(context);
        var clock = Clock.systemUTC();

        // make rules with the "use" action and our leftOperands visible to the evaluator in every scope
        PARTICIPANT_SCOPES.forEach(scope -> {
            ruleBindingRegistry.bind(ODRL_USE_ACTION, scope);
            ALL_KEYS.stream()
                    .flatMap(List::stream)
                    .forEach(key -> ruleBindingRegistry.bind(key, scope));
        });
        ruleBindingRegistry.dynamicBind(key -> ClaimReference.isClaim(key) ? Set.copyOf(PARTICIPANT_SCOPES) : Set.of());
        ruleBindingRegistry.bind(ODRL_USE_ACTION, POLICY_MONITOR_SCOPE);
        TIME_INTERVAL_KEYS.forEach(key -> ruleBindingRegistry.bind(key, POLICY_MONITOR_SCOPE));

        registerParticipantFunctions(CatalogPolicyContext.class, profile, claimsNamespace, clock);
        registerParticipantFunctions(ContractNegotiationPolicyContext.class, profile, claimsNamespace, clock);
        registerParticipantFunctions(TransferProcessPolicyContext.class, profile, claimsNamespace, clock);
        TIME_INTERVAL_KEYS.forEach(key -> registerTimeInterval(PolicyMonitorContext.class, key, clock));

        monitor.info("Registered policy constraints [timeInterval, purpose, location, membership, participant, credential, role, legalAdherence] for profile '%s' and scopes %s; timeInterval also for '%s'"
                .formatted(profile.name().toLowerCase(), PARTICIPANT_SCOPES, POLICY_MONITOR_SCOPE));
    }

    private <C extends ParticipantAgentPolicyContext> void registerParticipantFunctions(Class<C> contextType, CredentialProfile profile,
                                                                                       String claimsNamespace, Clock clock) {
        policyEngine.registerPreValidator(contextType, new AssigneeValidator<>(monitor, logEvaluations));
        TIME_INTERVAL_KEYS.forEach(key -> registerTimeInterval(contextType, key, clock));
        MEMBERSHIP_KEYS.forEach(key -> register(contextType, key, new MembershipConstraintFunction<>(profile.membershipCredentialType(), profile.inDataspace(dataspaceTrust::dataspaceId), monitor, logEvaluations)));
        PARTICIPANT_KEYS.forEach(key -> register(contextType, key, new ParticipantConstraintFunction<>(monitor, logEvaluations)));
        CREDENTIAL_KEYS.forEach(key -> register(contextType, key, new CredentialTypeConstraintFunction<>(monitor, logEvaluations)));

        var claims = new ClaimConstraintFunction<Permission, C>(profile.inDataspace(dataspaceTrust::dataspaceId), monitor, logEvaluations);
        registerDynamicFunction(contextType, Permission.class, claims);
        registerDynamicFunction(contextType, Prohibition.class, claims);
        registerDynamicFunction(contextType, Duty.class, claims);

        if (profile.supportsPurposeAndLocation()) {
            PURPOSE_KEYS.forEach(key -> register(contextType, key, new CredentialClaimConstraintFunction<>(
                    DATAPROCESSOR_CREDENTIAL_TYPE, claimsNamespace, PURPOSE_CLAIM, monitor, logEvaluations)));
            LOCATION_KEYS.forEach(key -> register(contextType, key, new CredentialClaimConstraintFunction<>(
                    DATAPROCESSOR_CREDENTIAL_TYPE, claimsNamespace, REGION_CLAIM, monitor, logEvaluations)));
        } else {
            PURPOSE_KEYS.forEach(key -> register(contextType, key, new UnavailableConstraintFunction<>("purpose", profile)));
            LOCATION_KEYS.forEach(key -> register(contextType, key, new UnavailableConstraintFunction<>("location", profile)));
        }

        if (profile.supportsDataAccessLevel()) {
            DATA_ACCESS_LEVEL_KEYS.forEach(key -> register(contextType, key, new CredentialClaimConstraintFunction<>(
                    DATAPROCESSOR_CREDENTIAL_TYPE, claimsNamespace, LEVEL_CLAIM, monitor, logEvaluations)));
        } else {
            DATA_ACCESS_LEVEL_KEYS.forEach(key -> register(contextType, key, new UnavailableConstraintFunction<>("DataAccess.level", profile)));
        }

        if (profile.supportsRoleAndLegalAdherence()) {
            ROLE_KEYS.forEach(key -> register(contextType, key, new RoleConstraintFunction<>(monitor, logEvaluations)));
            LEGAL_ADHERENCE_KEYS.forEach(key -> register(contextType, key, new LegalAdherenceConstraintFunction<>(monitor, logEvaluations)));
        } else {
            ROLE_KEYS.forEach(key -> register(contextType, key, new UnavailableConstraintFunction<>("role", profile)));
            LEGAL_ADHERENCE_KEYS.forEach(key -> register(contextType, key, new UnavailableConstraintFunction<>("legalAdherence", profile)));
        }
    }

    // The engine keys registrations on the concrete rule type, so each of Permission/Prohibition/Duty needs
    // its own registration; real instances (not method references) keep the functions' validate() reachable
    // for the Management API's policy validation.
    private <C extends ParticipantAgentPolicyContext> void register(Class<C> contextType, String key,
                                                                   AtomicConstraintRuleFunction<?, C> function) {
        registerFunction(contextType, Permission.class, key, function);
        registerFunction(contextType, Prohibition.class, key, function);
        registerFunction(contextType, Duty.class, key, function);
    }

    @SuppressWarnings("unchecked")
    private <R extends org.eclipse.edc.policy.model.Rule, C extends ParticipantAgentPolicyContext> void registerFunction(
            Class<C> contextType, Class<R> ruleType, String key, AtomicConstraintRuleFunction<?, C> function) {
        policyEngine.registerFunction(contextType, ruleType, key, (AtomicConstraintRuleFunction<R, C>) function);
    }

    @SuppressWarnings("unchecked")
    private <R extends org.eclipse.edc.policy.model.Rule, C extends ParticipantAgentPolicyContext> void registerDynamicFunction(
            Class<C> contextType, Class<R> ruleType, DynamicAtomicConstraintRuleFunction<?, C> function) {
        policyEngine.registerFunction(contextType, ruleType, (DynamicAtomicConstraintRuleFunction<R, C>) function);
    }

    private <C extends PolicyContext> void registerTimeInterval(Class<C> contextType, String key, Clock clock) {
        policyEngine.registerFunction(contextType, Permission.class, key, new TimeIntervalConstraintFunction<>(clock, monitor, logEvaluations));
        policyEngine.registerFunction(contextType, Prohibition.class, key, new TimeIntervalConstraintFunction<>(clock, monitor, logEvaluations));
        policyEngine.registerFunction(contextType, Duty.class, key, new TimeIntervalConstraintFunction<>(clock, monitor, logEvaluations));
    }
}
