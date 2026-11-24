package com.psnc.connector.policy;

import com.psnc.connector.policy.functions.CredentialClaimConstraintFunction;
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

        // (2 time + 2 purpose + 2 location + 3 membership + 1 participant + 3 credential + 1 role + 1 legalAdherence)
        // x 3 participant contexts x 3 rule types + 2 time aliases x 3 rule types in the policy-monitor context
        verify(policyEngine, times(141)).registerFunction(any(), any(), anyString(), any());

        verify(policyEngine).registerFunction(eq(CatalogPolicyContext.class), eq(Permission.class),
                eq(PolicyVocabulary.PSNC_POLICY_NAMESPACE + "purpose"), isA(CredentialClaimConstraintFunction.class));
        verify(policyEngine).registerFunction(eq(TransferProcessPolicyContext.class), eq(Permission.class),
                eq(PolicyVocabulary.EDC_NAMESPACE + "regionLocation"), isA(CredentialClaimConstraintFunction.class));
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
        verify(policyEngine, never()).registerPreValidator(eq(PolicyMonitorContext.class), any());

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
    }
}
