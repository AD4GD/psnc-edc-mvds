package com.psnc.connector.policy.party;

import org.eclipse.edc.participant.spi.ParticipantAgentPolicyContext;
import org.eclipse.edc.policy.engine.spi.PolicyValidatorRule;
import org.eclipse.edc.policy.model.Policy;
import org.eclipse.edc.spi.monitor.Monitor;

/**
 * Restricts a policy to its ODRL assignee: a policy that names an assignee is only fulfilled by the participant
 * whose identity (DID) equals it. A policy without an assignee applies to every participant.
 */
public class AssigneeValidator<C extends ParticipantAgentPolicyContext> implements PolicyValidatorRule<C> {

    private final Monitor monitor;
    private final boolean logEvaluations;

    public AssigneeValidator(Monitor monitor, boolean logEvaluations) {
        this.monitor = monitor;
        this.logEvaluations = logEvaluations;
    }

    @Override
    public Boolean apply(Policy policy, C context) {
        var assignee = policy.getAssignee();
        if (assignee == null || assignee.isBlank()) {
            return true;
        }

        var agent = context.participantAgent();
        var identity = agent != null ? agent.getIdentity() : null;
        var assigned = assignee.equals(identity);
        if (logEvaluations) {
            monitor.debug(() -> "Assignee check in scope '%s': assignee %s, participant %s -> %s"
                    .formatted(context.scope(), assignee, identity, assigned));
        }
        if (!assigned) {
            // the reason reaches the counter-party, so it names the requester but not the assignee
            context.reportProblem("Policy is assigned to a participant other than '%s'".formatted(identity));
        }
        return assigned;
    }

    @Override
    public String name() {
        return "Assignee";
    }
}
