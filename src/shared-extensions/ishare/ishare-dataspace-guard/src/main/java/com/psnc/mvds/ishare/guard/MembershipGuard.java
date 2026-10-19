package com.psnc.mvds.ishare.guard;

import org.eclipse.edc.participant.spi.ParticipantAgentPolicyContext;
import org.eclipse.edc.policy.engine.spi.PolicyValidatorRule;
import org.eclipse.edc.policy.model.Policy;
import org.eclipse.edc.spi.monitor.Monitor;

/**
 * The actual guard verdict, applied as a policy-engine <em>post-validator</em> so it runs on every
 * policy evaluation for incoming DSP interactions (catalog, contract negotiation, transfer) —
 * independent of what constraints the evaluated policy contains.
 *
 * <p>The checked identity is {@code ParticipantAgent.getIdentity()} — the caller identity verified
 * by the DCP token flow (a did:web in this dataspace), NOT a self-declared value.
 *
 * <p>Modes:
 * <ul>
 *   <li>{@code enforce} — non-members are rejected ({@code false} verdict → request unauthorized /
 *       catalog entry filtered).</li>
 *   <li>{@code audit} — everything is allowed, but would-be denials are logged. Safe rollout mode
 *       while PR registrations (capability_url → DID) are still incomplete.</li>
 * </ul>
 */
public class MembershipGuard {

    private final DataspaceMembershipService membershipService;
    private final Monitor monitor;
    private final boolean enforce;

    public MembershipGuard(DataspaceMembershipService membershipService, Monitor monitor, boolean enforce) {
        this.membershipService = membershipService;
        this.monitor = monitor;
        this.enforce = enforce;
    }

    public <C extends ParticipantAgentPolicyContext> PolicyValidatorRule<C> validator() {
        return this::validate;
    }

    private boolean validate(Policy policy, ParticipantAgentPolicyContext context) {
        var agent = context.participantAgent();
        var identity = agent == null ? null : agent.getIdentity();

        if (identity == null || identity.isBlank()) {
            return verdict(context, "(unknown identity)", "no verified participant identity on the request");
        }
        if (membershipService.isMember(identity)) {
            return true;
        }
        if (!membershipService.isLoaded()) {
            return verdict(context, identity, "membership not yet loaded from the Participant Registry");
        }
        return verdict(context, identity, "not a registered member of the dataspace");
    }

    private boolean verdict(ParticipantAgentPolicyContext context, String identity, String reason) {
        if (enforce) {
            monitor.warning("iShare dataspace guard DENIED participant '%s': %s".formatted(identity, reason));
            context.reportProblem("Dataspace membership check failed for participant '%s': %s".formatted(identity, reason));
            return false;
        }
        monitor.warning("iShare dataspace guard [AUDIT] would deny participant '%s': %s (allowed, mode=audit)".formatted(identity, reason));
        return true;
    }
}
