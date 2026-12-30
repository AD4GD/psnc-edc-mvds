package com.psnc.connector.policy;

import org.eclipse.edc.policy.engine.spi.PolicyContext;
import org.eclipse.edc.policy.engine.spi.PolicyValidatorRule;
import org.eclipse.edc.policy.engine.spi.RuleBindingRegistry;
import org.eclipse.edc.policy.model.AtomicConstraint;
import org.eclipse.edc.policy.model.Constraint;
import org.eclipse.edc.policy.model.LiteralExpression;
import org.eclipse.edc.policy.model.MultiplicityConstraint;
import org.eclipse.edc.policy.model.Permission;
import org.eclipse.edc.policy.model.Policy;
import org.eclipse.edc.policy.model.Rule;

import java.util.Optional;
import java.util.stream.Stream;

import static com.psnc.connector.policy.PolicyVocabulary.DELETION_KEYS;
import static com.psnc.connector.policy.PolicyVocabulary.ODRL_PURPOSE;

/**
 * Refuses a policy with a constraint that nothing in this runtime evaluates. A constraint bound to another scope passes:
 * EDC checks its {@code inForceDate} only from the transfer on. Prohibitions and duties about an action EDC does not
 * control, such as {@code odrl:distribute}, are contract terms and pass as well.
 */
public class KnownConstraintsValidator<C extends PolicyContext> implements PolicyValidatorRule<C> {

    private final RuleBindingRegistry bindings;

    public KnownConstraintsValidator(RuleBindingRegistry bindings) {
        this.bindings = bindings;
    }

    @Override
    public Boolean apply(Policy policy, C context) {
        var problem = policy.getPermissions().stream()
                .flatMap(permission -> Stream.concat(problemsOfPermission(permission, context.scope()),
                        permission.getDuties().stream().flatMap(duty -> problemsOfTerm(duty, context.scope()))))
                .findFirst()
                .or(() -> Stream.concat(policy.getProhibitions().stream(), policy.getObligations().stream())
                        .flatMap(rule -> problemsOfTerm(rule, context.scope()))
                        .findFirst());
        problem.ifPresent(context::reportProblem);
        return problem.isEmpty();
    }

    @Override
    public String name() {
        return "KnownConstraints";
    }

    // EDC leaves out a permission whose action it does not control, and its constraints with it
    private Stream<String> problemsOfPermission(Permission permission, String scope) {
        if (!isControlled(permission, scope) && !permission.getConstraints().isEmpty()) {
            return Stream.of("Permission constraints on the action '%s' cannot be evaluated".formatted(actionOf(permission).orElse(null)));
        }
        return unknownConstraints(permission);
    }

    private Stream<String> problemsOfTerm(Rule rule, String scope) {
        return isControlled(rule, scope) ? unknownConstraints(rule) : Stream.empty();
    }

    private boolean isControlled(Rule rule, String scope) {
        return actionOf(rule).filter(action -> bindings.isInScope(action, scope)).isPresent();
    }

    private Optional<String> actionOf(Rule rule) {
        return Optional.ofNullable(rule.getAction()).map(action -> action.getType());
    }

    private Stream<String> unknownConstraints(Rule rule) {
        return rule.getConstraints().stream()
                .flatMap(this::atomic)
                .filter(constraint -> !isKnown(constraint))
                .map(constraint -> "Constraint '%s' cannot be evaluated".formatted(constraint.getLeftExpression()));
    }

    private Stream<AtomicConstraint> atomic(Constraint constraint) {
        if (constraint instanceof MultiplicityConstraint several) {
            return several.getConstraints().stream().flatMap(this::atomic);
        }
        return Stream.of((AtomicConstraint) constraint);
    }

    private boolean isKnown(AtomicConstraint constraint) {
        return constraint.getLeftExpression() instanceof LiteralExpression left && left.getValue() instanceof String key
                && (ODRL_PURPOSE.equals(key) || !DELETION_KEYS.contains(key) && !bindings.bindings(key).isEmpty());
    }
}
