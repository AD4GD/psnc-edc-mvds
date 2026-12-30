package com.psnc.connector.policy.functions;

import com.psnc.connector.policy.vc.ParticipantCredentials;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential;
import org.eclipse.edc.participant.spi.ParticipantAgentPolicyContext;
import org.eclipse.edc.policy.engine.spi.AtomicConstraintRuleFunction;
import org.eclipse.edc.policy.model.Operator;
import org.eclipse.edc.policy.model.Prohibition;
import org.eclipse.edc.policy.model.Rule;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.result.Result;

/**
 * Requires the counter-party to present a certain credential. The holder decides what it presents, so there is no operator
 * for not holding one. When the credentials cannot be read a permission is not given and a prohibition applies.
 */
abstract class HeldCredentialConstraintFunction<R extends Rule, C extends ParticipantAgentPolicyContext> implements AtomicConstraintRuleFunction<R, C> {

    private static final String ACTIVE = "active";

    private final String operand;
    private final Monitor monitor;
    private final boolean logEvaluations;

    HeldCredentialConstraintFunction(String operand, Monitor monitor, boolean logEvaluations) {
        this.operand = operand;
        this.monitor = monitor;
        this.logEvaluations = logEvaluations;
    }

    protected abstract boolean satisfies(VerifiableCredential credential, String rightValue, C context);

    @Override
    public final boolean evaluate(Operator operator, Object rightValue, R rule, C context) {
        var validity = validate(operator, rightValue, rule);
        var credentials = ParticipantCredentials.credentialsOf(context.participantAgent());
        if (validity.failed() || credentials.failed()) {
            context.reportProblem(problem(validity.failed() ? validity.getFailureDetail() : credentials.getFailureDetail()));
            return rule instanceof Prohibition;
        }
        var held = credentials.getContent().stream().anyMatch(credential -> satisfies(credential, (String) rightValue, context));
        if (logEvaluations) {
            monitor.debug(() -> "Constraint '%s' %s: participant '%s' -> %s"
                    .formatted(operand, rightValue, context.participantAgent().getIdentity(), held));
        }
        return held;
    }

    @Override
    public Result<Void> validate(Operator operator, Object rightValue, R rule) {
        return operator == Operator.EQ && ACTIVE.equals(rightValue)
                ? Result.success()
                : Result.failure(problem("must be EQ '%s'".formatted(ACTIVE)));
    }

    protected String problem(String detail) {
        return "Constraint '%s': %s".formatted(operand, detail);
    }

    protected static boolean isOfType(VerifiableCredential credential, String expected) {
        return credential.getType().stream().anyMatch(type -> CredentialTypeConstraintFunction.isType(type, expected));
    }
}
