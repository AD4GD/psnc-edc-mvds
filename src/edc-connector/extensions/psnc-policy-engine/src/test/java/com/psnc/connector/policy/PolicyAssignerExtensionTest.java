package com.psnc.connector.policy;

import com.psnc.connector.policy.party.AssignerStamp;
import com.psnc.connector.policy.party.SingleAssigneeValidator;
import org.eclipse.edc.connector.controlplane.policy.spi.event.PolicyDefinitionCreated;
import org.eclipse.edc.connector.controlplane.policy.spi.event.PolicyDefinitionUpdated;
import org.eclipse.edc.connector.controlplane.policy.spi.store.PolicyDefinitionStore;
import org.eclipse.edc.junit.extensions.DependencyInjectionExtension;
import org.eclipse.edc.participantcontext.spi.identity.ParticipantIdentityResolver;
import org.eclipse.edc.spi.event.EventRouter;
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.eclipse.edc.validator.spi.JsonObjectValidatorRegistry;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;

import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.isA;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;

@ExtendWith(DependencyInjectionExtension.class)
class PolicyAssignerExtensionTest {

    private final EventRouter eventRouter = mock(EventRouter.class);
    private final JsonObjectValidatorRegistry validatorRegistry = mock(JsonObjectValidatorRegistry.class);

    @BeforeEach
    void setUp(ServiceExtensionContext context) {
        context.registerService(EventRouter.class, eventRouter);
        context.registerService(PolicyDefinitionStore.class, mock(PolicyDefinitionStore.class));
        context.registerService(ParticipantIdentityResolver.class, mock(ParticipantIdentityResolver.class));
        context.registerService(JsonObjectValidatorRegistry.class, validatorRegistry);
    }

    @Test
    void initialize_stampsCreatedAndUpdatedDefinitionsSynchronously(PolicyAssignerExtension extension, ServiceExtensionContext context) {
        extension.initialize(context);

        verify(eventRouter).registerSync(eq(PolicyDefinitionCreated.class), isA(AssignerStamp.class));
        verify(eventRouter).registerSync(eq(PolicyDefinitionUpdated.class), isA(AssignerStamp.class));
    }

    @Test
    void initialize_rejectsSeveralAssigneesOnBothManagementApis(PolicyAssignerExtension extension, ServiceExtensionContext context) {
        extension.initialize(context);

        verify(validatorRegistry).register(eq("https://w3id.org/edc/v0.0.1/ns/PolicyDefinition"), isA(SingleAssigneeValidator.class));
        verify(validatorRegistry).register(eq("v4:PolicyDefinition"), isA(SingleAssigneeValidator.class));
    }
}
