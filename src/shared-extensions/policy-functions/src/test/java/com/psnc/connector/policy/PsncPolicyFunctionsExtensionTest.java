package com.psnc.connector.policy;

import com.psnc.connector.policy.functions.CredentialTypeConstraintFunction;
import com.psnc.connector.policy.functions.LegalAdherenceConstraintFunction;
import com.psnc.connector.policy.functions.ParticipantConstraintFunction;
import com.psnc.connector.policy.functions.RoleConstraintFunction;
import com.psnc.connector.policy.functions.TimeIntervalConstraintFunction;
import com.psnc.connector.policy.functions.UnavailableConstraintFunction;
import com.psnc.connector.policy.party.AssigneeValidator;
import org.eclipse.edc.connector.controlplane.catalog.spi.policy.CatalogPolicyContext;
import org.eclipse.edc.connector.controlplane.contract.spi.policy.ContractNegotiationPolicyContext;
import org.eclipse.edc.connector.controlplane.contract.spi.policy.TransferProcessPolicyContext;
import org.eclipse.edc.connector.policy.monitor.spi.PolicyMonitorContext;
import org.eclipse.edc.junit.extensions.DependencyInjectionExtension;
import org.eclipse.edc.policy.engine.spi.PolicyEngine;
import org.eclipse.edc.policy.engine.spi.RuleBindingRegistry;
import org.eclipse.edc.policy.model.Duty;
import org.eclipse.edc.policy.model.Permission;
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;

import java.util.List;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.isA;
import static org.mockito.Mockito.doReturn;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;

@ExtendWith(DependencyInjectionExtension.class)
class PsncPolicyFunctionsExtensionTest {

    private final PolicyEngine policyEngine = mock(PolicyEngine.class);
    private final RuleBindingRegistry ruleBindingRegistry = mock(RuleBindingRegistry.class);

    @BeforeEach
    void setUp(ServiceExtensionContext context) {
        context.registerService(PolicyEngine.class, policyEngine);
        context.registerService(RuleBindingRegistry.class, ruleBindingRegistry);
    }

    @Test
    void initialize_registersFunctionsAndBindings(PsncPolicyFunctionsExtension extension, ServiceExtensionContext context) {
        extension.initialize(context);

        // (2 time + 2 purpose + 2 location + 3 membership + 1 participant + 3 credential + 1 role + 1 legalAdherence + 2 DataAccess.level + 7 of the framework)
        // x 4 participant contexts x 3 rule types + 2 time aliases x 3 rule types in the policy-monitor context + 3 usage terms
        verify(policyEngine, times(297)).registerFunction(any(), any(), anyString(), any());

        verify(policyEngine).registerFunction(eq(CatalogPolicyContext.class), eq(Permission.class),
                eq(PolicyVocabulary.PSNC_POLICY_NAMESPACE + "purpose"), isA(UnavailableConstraintFunction.class));
        verify(policyEngine).registerFunction(eq(TransferProcessPolicyContext.class), eq(Permission.class),
                eq(PolicyVocabulary.EDC_NAMESPACE + "regionLocation"), isA(UnavailableConstraintFunction.class));
        verify(policyEngine).registerFunction(eq(PolicyMonitorContext.class), eq(Duty.class),
                eq(PolicyVocabulary.PSNC_POLICY_NAMESPACE + "timeInterval"), isA(TimeIntervalConstraintFunction.class));
        verify(policyEngine).registerFunction(eq(ContractNegotiationPolicyContext.class), eq(Permission.class),
                eq(PolicyVocabulary.PSNC_POLICY_NAMESPACE + "participant"), isA(ParticipantConstraintFunction.class));
        verify(policyEngine).registerFunction(eq(CatalogPolicyContext.class), eq(Permission.class),
                eq(PolicyVocabulary.PSNC_POLICY_NAMESPACE + "credential"), isA(CredentialTypeConstraintFunction.class));
        verify(policyEngine).registerFunction(eq(CatalogPolicyContext.class), eq(Permission.class),
                eq(PolicyVocabulary.PSNC_POLICY_NAMESPACE + "role"), isA(UnavailableConstraintFunction.class));
        verify(policyEngine, never()).registerFunction(eq(PolicyMonitorContext.class), any(),
                eq(PolicyVocabulary.PSNC_POLICY_NAMESPACE + "participant"), any());

        verify(policyEngine).registerPreValidator(eq(CatalogPolicyContext.class), isA(AssigneeValidator.class));
        verify(policyEngine).registerPreValidator(eq(ContractNegotiationPolicyContext.class), isA(AssigneeValidator.class));
        verify(policyEngine).registerPreValidator(eq(TransferProcessPolicyContext.class), isA(AssigneeValidator.class));
        verify(policyEngine).registerPreValidator(eq(CatalogPolicyContext.class), isA(KnownConstraintsValidator.class));
        verify(policyEngine).registerPreValidator(eq(ContractNegotiationPolicyContext.class), isA(KnownConstraintsValidator.class));
        verify(policyEngine).registerPreValidator(eq(TransferProcessPolicyContext.class), isA(KnownConstraintsValidator.class));
        verify(policyEngine, never()).registerPreValidator(eq(PolicyMonitorContext.class), any());
        verify(policyEngine, never()).registerPreValidator(eq(RunningTransferPolicyContext.class), isA(KnownConstraintsValidator.class));

        verify(ruleBindingRegistry).bind(PolicyVocabulary.ODRL_USE_ACTION, CatalogPolicyContext.CATALOG_SCOPE);
        verify(ruleBindingRegistry).bind(PolicyVocabulary.ODRL_USE_ACTION, PolicyMonitorContext.POLICY_MONITOR_SCOPE);
        verify(ruleBindingRegistry).bind(PolicyVocabulary.EDC_NAMESPACE + "regionLocation", ContractNegotiationPolicyContext.NEGOTIATION_SCOPE);
        verify(ruleBindingRegistry).bind(PolicyVocabulary.PSNC_POLICY_NAMESPACE + "membership", CatalogPolicyContext.CATALOG_SCOPE);
        verify(ruleBindingRegistry).bind(PolicyVocabulary.PSNC_POLICY_NAMESPACE + "participant", TransferProcessPolicyContext.TRANSFER_SCOPE);
        verify(ruleBindingRegistry).bind(PolicyVocabulary.PSNC_POLICY_NAMESPACE + "credential", CatalogPolicyContext.CATALOG_SCOPE);
        verify(ruleBindingRegistry).bind(PolicyVocabulary.PSNC_POLICY_NAMESPACE + "role", CatalogPolicyContext.CATALOG_SCOPE);
        verify(ruleBindingRegistry).bind(PolicyVocabulary.PSNC_POLICY_NAMESPACE + "timeInterval", PolicyMonitorContext.POLICY_MONITOR_SCOPE);
    }

    @Test
    void initialize_withIshareProfile_registersTheIshareConcepts(PsncPolicyFunctionsExtension extension, ServiceExtensionContext context) {
        doReturn("ishare").when(context).getSetting(eq(CredentialProfile.SETTING), anyString());

        extension.initialize(context);

        verify(policyEngine).registerFunction(eq(CatalogPolicyContext.class), eq(Permission.class),
                eq(PolicyVocabulary.PSNC_POLICY_NAMESPACE + "role"), isA(RoleConstraintFunction.class));
        verify(policyEngine).registerFunction(eq(CatalogPolicyContext.class), eq(Permission.class),
                eq(PolicyVocabulary.PSNC_POLICY_NAMESPACE + "legalAdherence"), isA(LegalAdherenceConstraintFunction.class));
        verify(policyEngine).registerFunction(eq(CatalogPolicyContext.class), eq(Permission.class),
                eq(PolicyVocabulary.PSNC_POLICY_NAMESPACE + "purpose"), isA(UnavailableConstraintFunction.class));
        verify(policyEngine).registerFunction(eq(ContractNegotiationPolicyContext.class), eq(Permission.class),
                eq(PolicyVocabulary.EDC_NAMESPACE + "regionLocation"), isA(UnavailableConstraintFunction.class));
        verify(policyEngine).registerFunction(eq(ContractNegotiationPolicyContext.class), eq(Duty.class),
                eq("DataAccess.level"), isA(UnavailableConstraintFunction.class));
    }

    // EDC silently drops a constraint whose leftOperand is not bound to the scope, so a key that stored
    // policies use and that stops being bound turns those policies permissive.
    @ParameterizedTest
    @ValueSource(strings = {"dsh", "ishare"})
    void initialize_keepsEveryHistoricalKeyBound(String profile, PsncPolicyFunctionsExtension extension, ServiceExtensionContext context) {
        doReturn(profile).when(context).getSetting(eq(CredentialProfile.SETTING), anyString());

        extension.initialize(context);

        var ns = PolicyVocabulary.EDC_NAMESPACE;
        var psnc = PolicyVocabulary.PSNC_POLICY_NAMESPACE;
        var historicalKeys = List.of(
                psnc + "timeInterval", ns + "timeInterval", psnc + "purpose", ns + "purpose",
                psnc + "location", ns + "regionLocation", psnc + "membership", psnc + "participant",
                "MembershipCredential", ns + "MembershipCredential", "iSHARE.credential", ns + "iSHARE.credential",
                "DataAccess.level", ns + "DataAccess.level");
        for (var scope : List.of(CatalogPolicyContext.CATALOG_SCOPE, ContractNegotiationPolicyContext.NEGOTIATION_SCOPE,
                TransferProcessPolicyContext.TRANSFER_SCOPE)) {
            historicalKeys.forEach(key -> verify(ruleBindingRegistry).bind(key, scope));
        }
    }
}
