package com.psnc.connector.policy.functions;

import org.eclipse.edc.policy.engine.spi.AtomicConstraintRuleFunction;
import org.eclipse.edc.policy.engine.spi.PolicyContextImpl;
import org.eclipse.edc.policy.model.Operator;
import org.eclipse.edc.policy.model.Rule;
import org.eclipse.edc.spi.result.Result;

/**
 * Lets a constraint that is a contract term be saved. It belongs to a scope of its own that nothing is evaluated in, because
 * EDC leaves a constraint of another scope out of an evaluation: as one that is always met it would satisfy an {@code or}.
 */
public class UsageTermFunction<R extends Rule> implements AtomicConstraintRuleFunction<R, UsageTermFunction.Context> {

    public static final String SCOPE = "usage.terms";

    private final String action;

    /** {@code action} is the one the term is about. */
    public UsageTermFunction(String action) {
        this.action = action;
    }

    @Override
    public boolean evaluate(Operator operator, Object rightValue, R rule, Context context) {
        return false;
    }

    @Override
    public Result<Void> validate(Operator operator, Object rightValue, R rule) {
        return rule.getAction() != null && action.equals(rule.getAction().getType())
                ? Result.success()
                : Result.failure("The constraint is a usage term of the action '%s' only, no connector evaluates it".formatted(action));
    }

    public static final class Context extends PolicyContextImpl {
        @Override
        public String scope() {
            return SCOPE;
        }
    }
}
