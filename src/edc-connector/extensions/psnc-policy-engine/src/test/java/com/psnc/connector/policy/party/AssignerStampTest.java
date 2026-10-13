package com.psnc.connector.policy.party;

import org.eclipse.edc.connector.controlplane.policy.spi.PolicyDefinition;
import org.eclipse.edc.connector.controlplane.policy.spi.event.PolicyDefinitionCreated;
import org.eclipse.edc.connector.controlplane.policy.spi.store.PolicyDefinitionStore;
import org.eclipse.edc.participantcontext.spi.identity.ParticipantIdentityResolver;
import org.eclipse.edc.policy.model.Permission;
import org.eclipse.edc.policy.model.Policy;
import org.eclipse.edc.spi.event.EventEnvelope;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.result.StoreResult;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class AssignerStampTest {

    private static final String CONTEXT_ID = "provider-context";
    private static final String PROVIDER = "did:web:provider";

    private final PolicyDefinitionStore store = mock(PolicyDefinitionStore.class);
    private final ParticipantIdentityResolver identityResolver = mock(ParticipantIdentityResolver.class);
    private final AssignerStamp stamp = new AssignerStamp(store, identityResolver, mock(Monitor.class));

    @BeforeEach
    void setUp() {
        when(identityResolver.getParticipantId(CONTEXT_ID, "dataspace-protocol-http:2025-1")).thenReturn(PROVIDER);
        when(store.update(any())).thenAnswer(invocation -> StoreResult.success(invocation.getArgument(0)));
    }

    @Test
    void on_missingAssigner_setsOwningParticipant() {
        var definition = definitionWithAssigner(null);
        when(store.findById("policy-1")).thenReturn(definition);

        stamp.on(created("policy-1"));

        var stored = storedDefinition();
        assertThat(stored.getPolicy().getAssigner()).isEqualTo(PROVIDER);
        assertThat(stored.getPolicy().getAssignee()).isEqualTo("did:web:consumer");
        assertThat(stored.getPolicy().getPermissions()).hasSize(1);
        assertThat(stored.getParticipantContextId()).isEqualTo(CONTEXT_ID);
        assertThat(stored.getPrivateProperties()).containsEntry("note", "kept");
    }

    @Test
    void on_foreignAssigner_isReplaced() {
        when(store.findById("policy-1")).thenReturn(definitionWithAssigner("did:web:someone-else"));

        stamp.on(created("policy-1"));

        assertThat(storedDefinition().getPolicy().getAssigner()).isEqualTo(PROVIDER);
    }

    @Test
    void on_assignerAlreadyOwner_doesNotWrite() {
        when(store.findById("policy-1")).thenReturn(definitionWithAssigner(PROVIDER));

        stamp.on(created("policy-1"));

        verify(store, never()).update(any());
    }

    @Test
    void on_unresolvableParticipant_doesNotWrite() {
        when(identityResolver.getParticipantId(anyString(), anyString())).thenReturn(null);

        stamp.on(created("policy-1"));

        verify(store, never()).findById(any());
        verify(store, never()).update(any());
    }

    private PolicyDefinition storedDefinition() {
        var captor = ArgumentCaptor.forClass(PolicyDefinition.class);
        verify(store).update(captor.capture());
        return captor.getValue();
    }

    private static EventEnvelope<PolicyDefinitionCreated> created(String policyDefinitionId) {
        var event = PolicyDefinitionCreated.Builder.newInstance()
                .policyDefinitionId(policyDefinitionId)
                .participantContextId(CONTEXT_ID)
                .build();
        return EventEnvelope.Builder.newInstance().payload(event).at(System.currentTimeMillis()).build();
    }

    private static PolicyDefinition definitionWithAssigner(String assigner) {
        var policy = Policy.Builder.newInstance()
                .assigner(assigner)
                .assignee("did:web:consumer")
                .permission(Permission.Builder.newInstance().build())
                .build();
        return PolicyDefinition.Builder.newInstance()
                .id("policy-1")
                .participantContextId(CONTEXT_ID)
                .policy(policy)
                .privateProperty("note", "kept")
                .build();
    }
}
