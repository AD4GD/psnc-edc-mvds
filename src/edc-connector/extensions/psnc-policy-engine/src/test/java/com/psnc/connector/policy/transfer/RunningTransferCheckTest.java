package com.psnc.connector.policy.transfer;

import com.psnc.connector.policy.PsncPolicyFunctionsExtension;
import org.eclipse.edc.boot.system.injection.ObjectFactory;
import org.eclipse.edc.connector.controlplane.contract.spi.policy.TransferProcessPolicyContext;
import org.eclipse.edc.connector.controlplane.contract.spi.types.agreement.ContractAgreement;
import org.eclipse.edc.connector.dataplane.spi.iam.DataPlaneAccessTokenService;
import org.eclipse.edc.connector.policy.monitor.spi.PolicyMonitorContext;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.CredentialSubject;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.Issuer;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential;
import org.eclipse.edc.junit.extensions.DependencyInjectionExtension;
import org.eclipse.edc.policy.engine.PolicyEngineImpl;
import org.eclipse.edc.policy.engine.RuleBindingRegistryImpl;
import org.eclipse.edc.policy.engine.ScopeFilter;
import org.eclipse.edc.policy.engine.spi.PolicyEngine;
import org.eclipse.edc.policy.engine.spi.RuleBindingRegistry;
import org.eclipse.edc.policy.engine.validation.RuleValidator;
import org.eclipse.edc.policy.model.Action;
import org.eclipse.edc.policy.model.AtomicConstraint;
import org.eclipse.edc.policy.model.LiteralExpression;
import org.eclipse.edc.policy.model.Operator;
import org.eclipse.edc.policy.model.Permission;
import org.eclipse.edc.policy.model.Policy;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.result.Result;
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import pl.psnc.edc.dataspace.DataspaceTrust;
import pl.psnc.edc.dataspace.VerifiedCredentials;

import java.time.Instant;
import java.util.List;
import java.util.Map;
import java.util.Optional;

import static com.psnc.connector.policy.PolicyVocabulary.ODRL_USE_ACTION;
import static com.psnc.connector.policy.PolicyVocabulary.PSNC_POLICY_NAMESPACE;
import static org.assertj.core.api.Assertions.assertThat;
import static org.eclipse.edc.connector.policy.monitor.spi.PolicyMonitorContext.POLICY_MONITOR_SCOPE;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.doReturn;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

/** What EDC's policy monitor decides on a running transfer, with the real policy engine and this module's constraints. */
@ExtendWith(DependencyInjectionExtension.class)
class RunningTransferCheckTest {

    private static final String PROVIDER = "did:web:provider";
    private static final String CONSUMER = "did:web:consumer";

    private final RuleBindingRegistry bindings = new RuleBindingRegistryImpl();
    private final PolicyEngine engine = new PolicyEngineImpl(new ScopeFilter(bindings), new RuleValidator(bindings));
    private final VerifiedCredentials credentials = mock();

    @BeforeEach
    void setUp(ServiceExtensionContext context, ObjectFactory factory) {
        var monitor = mock(Monitor.class);
        when(monitor.withPrefix(anyString())).thenReturn(monitor);
        doReturn(monitor).when(context).getMonitor();
        engine.registerScope(POLICY_MONITOR_SCOPE, PolicyMonitorContext.class);
        context.registerService(PolicyEngine.class, engine);
        context.registerService(RuleBindingRegistry.class, bindings);
        context.registerService(DataspaceTrust.class, mock(DataspaceTrust.class));
        context.registerService(VerifiedCredentials.class, credentials);
        context.registerService(DataPlaneAccessTokenService.class, mock(DataPlaneAccessTokenService.class));
        factory.constructInstance(PsncPolicyFunctionsExtension.class).initialize(context);
        factory.constructInstance(RunningTransferExtension.class).initialize(context);
        holds(Result.success(List.of(credential("MembershipCredential"), credential("SoilCredential"))));
    }

    @Test
    void continuesWhileTheConsumerHoldsWhatTheAgreementAskedFor() {
        assertThat(monitored(requiring("SoilCredential")).succeeded()).isTrue();
    }

    @Test
    void endsWithTheMembership_whateverThePolicySays() {
        holds(Result.failure("no longer holds a valid MembershipCredential"));

        assertThat(monitored(Policy.Builder.newInstance().permission(use()).build()).getFailureDetail()).contains("no longer holds a valid MembershipCredential");
    }

    @Test
    void endsWithACredentialThePolicyAskedFor() {
        holds(Result.success(List.of(credential("MembershipCredential"))));

        assertThat(monitored(requiring("SoilCredential")).failed()).isTrue();
        assertThat(monitored(Policy.Builder.newInstance().permission(use()).build()).succeeded()).isTrue();
    }

    @Test
    void continuesWhenTheConsumersCredentialsWereNeverRecorded() {
        when(credentials.stillValid(PROVIDER, CONSUMER)).thenReturn(Optional.empty());

        assertThat(monitored(requiring("SoilCredential")).succeeded()).isTrue();
    }

    // the iSHARE guard refuses everybody until it has loaded the registry; a termination cannot be undone
    @Test
    void doesNotApplyChecksOfTransferRequests() {
        engine.registerPostValidator(TransferProcessPolicyContext.class, (policy, context) -> false);

        assertThat(monitored(requiring("SoilCredential")).succeeded()).isTrue();
    }

    private Result<Void> monitored(Policy policy) {
        var agreement = ContractAgreement.Builder.newInstance().providerId(PROVIDER).consumerId(CONSUMER).assetId("asset-1").policy(policy).build();
        return engine.evaluate(policy, new PolicyMonitorContext(Instant.now(), agreement));
    }

    private void holds(Result<List<VerifiableCredential>> result) {
        when(credentials.stillValid(PROVIDER, CONSUMER)).thenReturn(Optional.of(result));
    }

    private static Policy requiring(String type) {
        return Policy.Builder.newInstance().permission(use(AtomicConstraint.Builder.newInstance()
                .leftExpression(new LiteralExpression(PSNC_POLICY_NAMESPACE + "credential")).operator(Operator.EQ)
                .rightExpression(new LiteralExpression(type)).build())).build();
    }

    private static Permission use(AtomicConstraint... constraints) {
        return Permission.Builder.newInstance().action(Action.Builder.newInstance().type(ODRL_USE_ACTION).build()).constraints(List.of(constraints)).build();
    }

    private static VerifiableCredential credential(String type) {
        return VerifiableCredential.Builder.newInstance().type(type).issuer(new Issuer("did:web:hub", Map.of())).issuanceDate(Instant.EPOCH)
                .credentialSubject(CredentialSubject.Builder.newInstance().id(CONSUMER).claim("country", "PL").build()).build();
    }
}
