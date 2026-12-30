package com.psnc.connector.policy;

import com.psnc.connector.policy.functions.AttributeConstraintFunction;
import com.psnc.connector.policy.functions.AuthorizationConstraintFunction;
import com.psnc.connector.policy.functions.CatalogueConstraintFunction;
import com.psnc.connector.policy.functions.ClaimConstraintFunction;
import com.psnc.connector.policy.functions.CredentialTypeConstraintFunction;
import com.psnc.connector.policy.functions.LegalAdherenceConstraintFunction;
import com.psnc.connector.policy.functions.MembershipClaimConstraintFunction;
import com.psnc.connector.policy.functions.MembershipConstraintFunction;
import com.psnc.connector.policy.functions.ParticipantConstraintFunction;
import com.psnc.connector.policy.functions.RoleConstraintFunction;
import com.psnc.connector.policy.functions.TimeIntervalConstraintFunction;
import com.psnc.connector.policy.functions.UnavailableConstraintFunction;
import com.psnc.connector.policy.functions.UsageTermFunction;
import com.psnc.connector.policy.party.AssigneeValidator;
import com.psnc.connector.policy.party.OwnDataspaceValidator;
import com.psnc.connector.policy.party.RequestedOfferings;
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
import org.eclipse.edc.policy.model.Operator;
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

import static com.psnc.connector.policy.PolicyVocabulary.ASSURANCE_LEVEL_KEY;
import static com.psnc.connector.policy.PolicyVocabulary.ATTRIBUTE_KEY;
import static com.psnc.connector.policy.PolicyVocabulary.AUTHORIZATION_KEY;
import static com.psnc.connector.policy.PolicyVocabulary.CATALOGUE_KEY;
import static com.psnc.connector.policy.PolicyVocabulary.COUNTRY_KEY;
import static com.psnc.connector.policy.PolicyVocabulary.CREDENTIAL_KEYS;
import static com.psnc.connector.policy.PolicyVocabulary.DATA_ACCESS_LEVEL_KEYS;
import static com.psnc.connector.policy.PolicyVocabulary.DATA_SPACE_KEY;
import static com.psnc.connector.policy.PolicyVocabulary.DELETION_KEYS;
import static com.psnc.connector.policy.PolicyVocabulary.FRAMEWORK_KEYS;
import static com.psnc.connector.policy.PolicyVocabulary.LEGAL_ADHERENCE_KEYS;
import static com.psnc.connector.policy.PolicyVocabulary.LOCATION_KEYS;
import static com.psnc.connector.policy.PolicyVocabulary.MEMBERSHIP_KEYS;
import static com.psnc.connector.policy.PolicyVocabulary.MEMBER_OF_KEY;
import static com.psnc.connector.policy.PolicyVocabulary.ODRL_DELETE_ACTION;
import static com.psnc.connector.policy.PolicyVocabulary.ODRL_DISTRIBUTE_ACTION;
import static com.psnc.connector.policy.PolicyVocabulary.ODRL_PURPOSE;
import static com.psnc.connector.policy.PolicyVocabulary.ODRL_USE_ACTION;
import static com.psnc.connector.policy.PolicyVocabulary.PARTICIPANT_KEYS;
import static com.psnc.connector.policy.PolicyVocabulary.PSNC_POLICY_NAMESPACE;
import static com.psnc.connector.policy.PolicyVocabulary.PURPOSE_KEYS;
import static com.psnc.connector.policy.PolicyVocabulary.ROLE_KEYS;
import static com.psnc.connector.policy.PolicyVocabulary.TIME_INTERVAL_KEYS;
import static com.psnc.connector.policy.RunningTransferPolicyContext.RUNNING_TRANSFER_SCOPE;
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
 *     terminated once they leave the permitted window;</li>
 *     <li>in the <b>running transfer</b> scope, with the credentials the consumer still holds.</li>
 * </ul>
 * All functions are registered for permissions, prohibitions and duties, and implement
 * {@code AtomicConstraintRuleFunction#validate}, so malformed policy definitions are rejected by the
 * Management API's policy validation instead of failing silently at evaluation time.
 * <p>
 * Which credential carries each concept depends on {@link CredentialProfile}. A concept the profile cannot
 * evaluate is bound to a function that rejects it at save and fails closed at evaluation.
 * <p>
 * Except for running transfers, {@link KnownConstraintsValidator} refuses a policy with a constraint nothing here
 * evaluates, and {@link AssigneeValidator} additionally restricts a policy that names an ODRL
 * assignee to that participant; the {@code participant} constraint restricts a rule to several.
 */
@Extension(PsncPolicyFunctionsExtension.NAME)
public class PsncPolicyFunctionsExtension implements ServiceExtension {

    public static final String NAME = "PSNC Policy Functions";

    /**
     * When {@code true}, each constraint function emits a per-evaluation DEBUG line (the result of every
     * timeInterval/membership/participant/... check). Off by default, because the constraints are evaluated
     * on every catalog crawl and would otherwise flood the log.
     */
    public static final String EVALUATION_LOGGING_SETTING = "edc.policy.constraint.logging.enabled";

    private static final List<String> PARTICIPANT_SCOPES = List.of(CATALOG_SCOPE, NEGOTIATION_SCOPE, TRANSFER_SCOPE, RUNNING_TRANSFER_SCOPE);
    private static final List<List<String>> ALL_KEYS = List.of(
            TIME_INTERVAL_KEYS, PURPOSE_KEYS, LOCATION_KEYS, MEMBERSHIP_KEYS, PARTICIPANT_KEYS,
            CREDENTIAL_KEYS, ROLE_KEYS, LEGAL_ADHERENCE_KEYS, DATA_ACCESS_LEVEL_KEYS, FRAMEWORK_KEYS);
    private static final Set<Operator> LIST_OPERATORS = Set.of(Operator.EQ, Operator.IS_ANY_OF);
    private static final Set<Operator> CLAIM_OPERATORS = Set.of(Operator.EQ, Operator.NEQ, Operator.IN, Operator.IS_ANY_OF, Operator.IS_NONE_OF);

    @Inject
    private RuleBindingRegistry ruleBindingRegistry;
    @Inject
    private PolicyEngine policyEngine;
    @Inject
    private Monitor monitor;
    @Inject
    private DataspaceTrust dataspaceTrust;

    private final RequestedOfferings offerings = new RequestedOfferings();
    private boolean logEvaluations;

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public void initialize(ServiceExtensionContext context) {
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

        registerParticipantFunctions(CatalogPolicyContext.class, profile, clock);
        registerParticipantFunctions(ContractNegotiationPolicyContext.class, profile, clock);
        registerParticipantFunctions(TransferProcessPolicyContext.class, profile, clock);
        policyEngine.registerScope(RUNNING_TRANSFER_SCOPE, RunningTransferPolicyContext.class);
        registerParticipantFunctions(RunningTransferPolicyContext.class, profile, clock);
        // not for running transfers: EDC's policy monitor evaluates some terms on its own
        registerKnownConstraints(CatalogPolicyContext.class);
        registerKnownConstraints(ContractNegotiationPolicyContext.class);
        registerKnownConstraints(TransferProcessPolicyContext.class);
        TIME_INTERVAL_KEYS.forEach(key -> registerTimeInterval(PolicyMonitorContext.class, key, clock));
        registerUsageTerms();

        monitor.info("Registered policy constraints [timeInterval, membership, participant, credential, role, legalAdherence, country, memberOf, assuranceLevel, dataSpace, attribute, catalogue, authorization] for profile '%s' and scopes %s; timeInterval also for '%s'"
                .formatted(profile.name().toLowerCase(), PARTICIPANT_SCOPES, POLICY_MONITOR_SCOPE));
    }

    private <C extends ParticipantAgentPolicyContext> void registerKnownConstraints(Class<C> contextType) {
        policyEngine.registerPreValidator(contextType, new KnownConstraintsValidator<>(ruleBindingRegistry));
    }

    private <C extends ParticipantAgentPolicyContext> void registerParticipantFunctions(Class<C> contextType, CredentialProfile profile, Clock clock) {
        policyEngine.registerPreValidator(contextType, new AssigneeValidator<>(monitor, logEvaluations));
        policyEngine.registerPreValidator(contextType, offerings.preValidator());
        TIME_INTERVAL_KEYS.forEach(key -> registerTimeInterval(contextType, key, clock));
        MEMBERSHIP_KEYS.forEach(key -> register(contextType, key, new MembershipConstraintFunction<>(profile.membershipCredentialType(), dataspaceTrust::dataspaceId, monitor, logEvaluations)));
        PARTICIPANT_KEYS.forEach(key -> register(contextType, key, new ParticipantConstraintFunction<>(monitor, logEvaluations)));
        CREDENTIAL_KEYS.forEach(key -> register(contextType, key, new CredentialTypeConstraintFunction<>(monitor, logEvaluations)));

        var claims = new ClaimConstraintFunction<Permission, C>(profile.inDataspace(dataspaceTrust::dataspaceId), monitor, logEvaluations);
        registerDynamicFunction(contextType, Permission.class, claims);
        registerDynamicFunction(contextType, Prohibition.class, claims);
        registerDynamicFunction(contextType, Duty.class, claims);

        PURPOSE_KEYS.forEach(key -> register(contextType, key, new UnavailableConstraintFunction<>("purpose", profile)));
        LOCATION_KEYS.forEach(key -> register(contextType, key, new UnavailableConstraintFunction<>("location", profile)));
        DATA_ACCESS_LEVEL_KEYS.forEach(key -> register(contextType, key, new UnavailableConstraintFunction<>("DataAccess.level", profile)));

        if (profile.supportsRoleAndLegalAdherence()) {
            ROLE_KEYS.forEach(key -> register(contextType, key, new RoleConstraintFunction<>(monitor, logEvaluations)));
            LEGAL_ADHERENCE_KEYS.forEach(key -> register(contextType, key, new LegalAdherenceConstraintFunction<>(monitor, logEvaluations)));
        } else {
            ROLE_KEYS.forEach(key -> register(contextType, key, new UnavailableConstraintFunction<>("role", profile)));
            LEGAL_ADHERENCE_KEYS.forEach(key -> register(contextType, key, new UnavailableConstraintFunction<>("legalAdherence", profile)));
        }

        register(contextType, ATTRIBUTE_KEY, new AttributeConstraintFunction<>(monitor, logEvaluations));
        if (profile.supportsFrameworkCredentials()) {
            policyEngine.registerPreValidator(contextType, new OwnDataspaceValidator<>(dataspaceTrust::dataspaceId));
            register(contextType, COUNTRY_KEY, new MembershipClaimConstraintFunction<>("country", CLAIM_OPERATORS, monitor, logEvaluations));
            register(contextType, MEMBER_OF_KEY, new MembershipClaimConstraintFunction<>("memberOf", CLAIM_OPERATORS, monitor, logEvaluations));
            register(contextType, ASSURANCE_LEVEL_KEY, new MembershipClaimConstraintFunction<>("assuranceLevel", CLAIM_OPERATORS, monitor, logEvaluations));
            register(contextType, DATA_SPACE_KEY, new MembershipClaimConstraintFunction<>("dataSpace", LIST_OPERATORS, monitor, logEvaluations));
            register(contextType, CATALOGUE_KEY, new CatalogueConstraintFunction<>(monitor, logEvaluations));
            register(contextType, AUTHORIZATION_KEY, new AuthorizationConstraintFunction<>(offerings, monitor, logEvaluations));
        } else {
            FRAMEWORK_KEYS.stream().filter(key -> !key.equals(ATTRIBUTE_KEY)).forEach(key -> register(contextType, key,
                    new UnavailableConstraintFunction<>(key.substring(PSNC_POLICY_NAMESPACE.length()), profile)));
        }
    }

    private void registerUsageTerms() {
        Stream.concat(Stream.of(ODRL_DISTRIBUTE_ACTION, ODRL_DELETE_ACTION, ODRL_PURPOSE), DELETION_KEYS.stream())
                .forEach(term -> ruleBindingRegistry.bind(term, UsageTermFunction.SCOPE));
        policyEngine.registerFunction(UsageTermFunction.Context.class, Permission.class, ODRL_PURPOSE, new UsageTermFunction<>(ODRL_USE_ACTION));
        DELETION_KEYS.forEach(key -> policyEngine.registerFunction(UsageTermFunction.Context.class, Duty.class, key, new UsageTermFunction<>(ODRL_DELETE_ACTION)));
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
