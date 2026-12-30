package com.psnc.connector.policy;

import org.eclipse.edc.connector.controlplane.catalog.spi.policy.CatalogPolicyContext;
import org.eclipse.edc.participant.spi.ParticipantAgent;
import org.eclipse.edc.policy.engine.PolicyEngineImpl;
import org.eclipse.edc.policy.engine.RuleBindingRegistryImpl;
import org.eclipse.edc.policy.engine.ScopeFilter;
import org.eclipse.edc.policy.engine.spi.PolicyEngine;
import org.eclipse.edc.policy.engine.validation.RuleValidator;
import org.eclipse.edc.policy.model.Action;
import org.eclipse.edc.policy.model.AtomicConstraint;
import org.eclipse.edc.policy.model.Constraint;
import org.eclipse.edc.policy.model.Duty;
import org.eclipse.edc.policy.model.LiteralExpression;
import org.eclipse.edc.policy.model.Operator;
import org.eclipse.edc.policy.model.OrConstraint;
import org.eclipse.edc.policy.model.Permission;
import org.eclipse.edc.policy.model.Policy;
import org.eclipse.edc.policy.model.Prohibition;
import org.eclipse.edc.spi.result.Result;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.Map;
import java.util.Set;

import static com.psnc.connector.policy.PolicyVocabulary.ODRL_USE_ACTION;
import static org.assertj.core.api.Assertions.assertThat;
import static org.eclipse.edc.connector.controlplane.catalog.spi.policy.CatalogPolicyContext.CATALOG_SCOPE;

class KnownConstraintsValidatorTest {

    private static final String ODRL = "http://www.w3.org/ns/odrl/2/";
    private static final String KNOWN = "known";
    private static final String UNKNOWN = "unknown";
    private static final String CHECKED_AT_TRANSFER = "checked-at-transfer";

    private PolicyEngine engine;

    @BeforeEach
    void setUp() {
        var bindings = new RuleBindingRegistryImpl();
        bindings.bind(ODRL_USE_ACTION, CATALOG_SCOPE);
        bindings.bind(KNOWN, CATALOG_SCOPE);
        bindings.bind(CHECKED_AT_TRANSFER, "transfer.process");
        bindings.dynamicBind(key -> key.startsWith("claim/") ? Set.of(CATALOG_SCOPE) : Set.of());
        engine = new PolicyEngineImpl(new ScopeFilter(bindings), new RuleValidator(bindings));
        engine.registerScope(CATALOG_SCOPE, CatalogPolicyContext.class);
        engine.registerPreValidator(CatalogPolicyContext.class, new KnownConstraintsValidator<>(bindings));
        engine.registerFunction(CatalogPolicyContext.class, Permission.class, KNOWN, (operator, right, rule, context) -> "yes".equals(right));
    }

    @Test
    void aKnownConstraint_decides() {
        assertThat(evaluate(use(is(KNOWN, "yes"))).succeeded()).isTrue();
        assertThat(evaluate(use(is(KNOWN, "no"))).succeeded()).isFalse();
    }

    @Test
    void aPolicyWithoutConstraints_isFulfilled() {
        assertThat(evaluate(use()).succeeded()).isTrue();
    }

    @Test
    void anUnknownConstraint_refusesThePolicyAndIsNamed() {
        var result = evaluate(use(is(KNOWN, "yes"), is(UNKNOWN, "x")));

        assertThat(result.failed()).isTrue();
        assertThat(result.getFailureDetail()).contains(UNKNOWN);
    }

    @Test
    void anUnknownConstraintInsideAnAlternative_refusesThePolicy() {
        var either = OrConstraint.Builder.newInstance().constraints(List.of(is(KNOWN, "yes"), is(UNKNOWN, "x"))).build();

        assertThat(evaluate(use(either)).failed()).isTrue();
    }

    @Test
    void aConstrainedPermissionForAnotherAction_refusesThePolicy() {
        var read = Permission.Builder.newInstance().action(action("read")).constraint(is(KNOWN, "no")).build();

        assertThat(evaluate(Policy.Builder.newInstance().permission(read)).failed()).isTrue();
    }

    @Test
    void aProhibitionOfUseWithAnUnknownConstraint_refusesThePolicy() {
        var prohibition = Prohibition.Builder.newInstance().action(action("use")).constraint(is(UNKNOWN, "x")).build();

        assertThat(evaluate(use().prohibition(prohibition)).failed()).isTrue();
    }

    @Test
    void constraintsCheckedElsewhereOrByPattern_areKnown() {
        assertThat(evaluate(use(is(CHECKED_AT_TRANSFER, "x"))).succeeded()).isTrue();
        // refused by the engine, which has no function for it here, and not as unknown
        assertThat(evaluate(use(is("claim/Any/path", "x"))).getFailureDetail()).doesNotContain("cannot be evaluated");
    }

    @Test
    void usageTerms_doNotRefuseThePolicy() {
        var noRedistribution = Prohibition.Builder.newInstance().action(action("distribute")).build();
        var deletion = Duty.Builder.newInstance().action(action("delete")).constraint(is(ODRL + "elapsedTime", "P30D")).build();

        assertThat(evaluate(use(is(ODRL + "purpose", "research")).prohibition(noRedistribution).duty(deletion)).succeeded()).isTrue();
    }

    private Result<Void> evaluate(Policy.Builder policy) {
        return engine.evaluate(policy.build(), new CatalogPolicyContext(new ParticipantAgent("did:web:consumer", Map.of(), Map.of())));
    }

    private static Policy.Builder use(Constraint... constraints) {
        return Policy.Builder.newInstance().permission(
                Permission.Builder.newInstance().action(action("use")).constraints(List.of(constraints)).build());
    }

    private static Action action(String name) {
        return Action.Builder.newInstance().type(ODRL + name).build();
    }

    private static AtomicConstraint is(String left, String right) {
        return AtomicConstraint.Builder.newInstance().leftExpression(new LiteralExpression(left))
                .operator(Operator.EQ).rightExpression(new LiteralExpression(right)).build();
    }
}
