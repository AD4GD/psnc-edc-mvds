package com.psnc.mvds.ishare.guard;

import org.eclipse.edc.participant.spi.ParticipantAgent;
import org.eclipse.edc.participant.spi.ParticipantAgentPolicyContext;
import org.eclipse.edc.policy.model.Policy;
import org.eclipse.edc.spi.monitor.Monitor;
import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.contains;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class MembershipGuardTest {

    private static final String MEMBER_DID = "did:web:member-ih:alice";
    private static final String STRANGER_DID = "did:web:stranger-ih:mallory";

    private final DataspaceMembershipService membershipService = mock(DataspaceMembershipService.class);
    private final Monitor monitor = new Monitor() {
    };
    private final Policy policy = Policy.Builder.newInstance().build();

    private ParticipantAgentPolicyContext contextFor(String identity) {
        var context = mock(ParticipantAgentPolicyContext.class);
        if (identity != null) {
            var agent = mock(ParticipantAgent.class);
            when(agent.getIdentity()).thenReturn(identity);
            when(context.participantAgent()).thenReturn(agent);
        }
        return context;
    }

    @Test
    void allowsMember() {
        when(membershipService.isMember(MEMBER_DID)).thenReturn(true);
        when(membershipService.isLoaded()).thenReturn(true);
        var context = contextFor(MEMBER_DID);

        var result = new MembershipGuard(membershipService, monitor, true).validator().apply(policy, context);

        assertThat(result).isTrue();
        verify(context, never()).reportProblem(anyString());
    }

    @Test
    void enforceRejectsNonMember() {
        when(membershipService.isMember(STRANGER_DID)).thenReturn(false);
        when(membershipService.isLoaded()).thenReturn(true);
        var context = contextFor(STRANGER_DID);

        var result = new MembershipGuard(membershipService, monitor, true).validator().apply(policy, context);

        assertThat(result).isFalse();
        verify(context).reportProblem(contains(STRANGER_DID));
    }

    @Test
    void auditAllowsNonMember() {
        when(membershipService.isMember(STRANGER_DID)).thenReturn(false);
        when(membershipService.isLoaded()).thenReturn(true);
        var context = contextFor(STRANGER_DID);

        var result = new MembershipGuard(membershipService, monitor, false).validator().apply(policy, context);

        assertThat(result).isTrue();
        verify(context, never()).reportProblem(anyString());
    }

    @Test
    void enforceRejectsMissingIdentity() {
        var context = contextFor(null); // no participant agent at all

        var result = new MembershipGuard(membershipService, monitor, true).validator().apply(policy, context);

        assertThat(result).isFalse();
    }

    @Test
    void enforceRejectsWhileMembershipNotLoaded() {
        when(membershipService.isMember(STRANGER_DID)).thenReturn(false);
        when(membershipService.isLoaded()).thenReturn(false);
        var context = contextFor(STRANGER_DID);

        var result = new MembershipGuard(membershipService, monitor, true).validator().apply(policy, context);

        assertThat(result).isFalse();
        verify(context).reportProblem(contains("not yet loaded"));
    }

    @Test
    void staticallyAllowedIdentityPassesEvenBeforeLoad() {
        // isMember covers the static allowlist inside the service; the guard only sees the verdict
        when(membershipService.isMember(MEMBER_DID)).thenReturn(true);
        when(membershipService.isLoaded()).thenReturn(false);
        var context = contextFor(MEMBER_DID);

        var result = new MembershipGuard(membershipService, monitor, true).validator().apply(policy, context);

        assertThat(result).isTrue();
    }
}
