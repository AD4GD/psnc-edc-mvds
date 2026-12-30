package com.psnc.connector.policy;

import org.eclipse.edc.boot.system.injection.ObjectFactory;
import org.eclipse.edc.connector.controlplane.catalog.spi.policy.CatalogPolicyContext;
import org.eclipse.edc.connector.controlplane.contract.spi.policy.ContractNegotiationPolicyContext;
import org.eclipse.edc.connector.controlplane.contract.spi.policy.TransferProcessPolicyContext;
import org.eclipse.edc.connector.controlplane.contract.spi.types.agreement.ContractAgreement;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.CredentialSubject;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.Issuer;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential;
import org.eclipse.edc.junit.extensions.DependencyInjectionExtension;
import org.eclipse.edc.participant.spi.ParticipantAgent;
import org.eclipse.edc.policy.engine.PolicyEngineImpl;
import org.eclipse.edc.policy.engine.RuleBindingRegistryImpl;
import org.eclipse.edc.policy.engine.ScopeFilter;
import org.eclipse.edc.policy.engine.spi.PolicyEngine;
import org.eclipse.edc.policy.engine.spi.RuleBindingRegistry;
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
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.junit.jupiter.params.provider.ValueSource;
import pl.psnc.edc.dataspace.DataspaceTrust;

import java.time.Instant;
import java.util.List;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.eclipse.edc.policy.model.Operator.EQ;
import static org.eclipse.edc.policy.model.Operator.IS_ANY_OF;
import static org.eclipse.edc.policy.model.Operator.LEQ;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.doReturn;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

/** The policy vocabulary (PTF 12.2, access authorization module) and the usage terms (12.3), saved and evaluated by EDC's engine. */
@ExtendWith(DependencyInjectionExtension.class)
class TrustFrameworkPolicyTest {

    private static final String PSNC = PolicyVocabulary.PSNC_POLICY_NAMESPACE;
    private static final String ODRL = "http://www.w3.org/ns/odrl/2/";
    private static final String PROVIDER = "did:web:provider";
    private static final String OFFERING = "parcels";
    private static final Map<String, Object> MEMBER = Map.of("country", "PL", "dataSpace", "ceads", "assuranceLevel", "substantial", "memberOf", "did:web:community");

    private final RuleBindingRegistry bindings = new RuleBindingRegistryImpl();
    private final PolicyEngine engine = new PolicyEngineImpl(new ScopeFilter(bindings), new RuleValidator(bindings));
    private final DataspaceTrust trust = mock();

    @BeforeEach
    void setUp(ServiceExtensionContext context, ObjectFactory factory) {
        context.registerService(PolicyEngine.class, engine);
        context.registerService(RuleBindingRegistry.class, bindings);
        context.registerService(DataspaceTrust.class, trust);
        when(trust.dataspaceId()).thenReturn("ceads");
        factory.constructInstance(PsncPolicyFunctionsExtension.class).initialize(context);
    }

    @ParameterizedTest
    @CsvSource(delimiter = '|', value = {
            "country        | EQ         | PL                              | true",
            "country        | EQ         | DE                              | false",
            "country        | IS_ANY_OF  | DE, PL                          | true",
            "country        | IS_NONE_OF | DE, FR                          | true",
            "memberOf       | EQ         | did:web:community               | true",
            "memberOf       | EQ         | did:web:other                   | false",
            "assuranceLevel | EQ         | substantial                     | true",
            "assuranceLevel | EQ         | basic                           | false",
            "dataSpace      | IS_ANY_OF  | other, ceads                    | true",
            "dataSpace      | EQ         | other                           | false",
            "attribute      | EQ         | DataSharingInitiativeCredential | true",
            "attribute      | IS_ANY_OF  | Other,DataSharingInitiativeCredential | true",
            "attribute      | EQ         | OtherCredential                 | false",
            "catalogue      | EQ         | active                          | false",
            "membership     | EQ         | active                          | true"})
    void aConditionIsSavedAndDecides(String operand, Operator operator, String expected, boolean satisfied) {
        var policy = use(is(PSNC + operand, operator, expected)).build();
        var consumer = agent(credential("MembershipCredential", MEMBER), credential("DataSharingInitiativeCredential", Map.of("role", "x")));

        assertThat(engine.validate(policy).succeeded()).isTrue();
        assertThat(engine.evaluate(policy, new CatalogPolicyContext(consumer)).succeeded()).isEqualTo(satisfied);
        assertThat(engine.evaluate(policy, new ContractNegotiationPolicyContext(consumer)).succeeded()).isEqualTo(satisfied);
    }

    @Test
    void aClaimNobodyStates_admitsNobody() {
        var withoutCommunity = agent(credential("MembershipCredential", Map.of("country", "PL")));

        assertThat(inCatalog(use(is(PSNC + "memberOf", EQ, "did:web:community")), withoutCommunity).failed()).isTrue();
        assertThat(inCatalog(use(is(PSNC + "country", EQ, "PL")), agent(credential("Other", Map.of("country", "PL")))).failed()).isTrue();
    }

    @Test
    void theCatalogueIsAdmittedByItsCredential() {
        var catalogue = agent(credential("FederatedCatalogCredential", Map.of("dataSpace", "ceads")));

        assertThat(inCatalog(use(is(PSNC + "catalogue", EQ, "active")), catalogue).succeeded()).isTrue();
    }

    @ParameterizedTest
    @CsvSource(delimiter = '|', value = {
            "attribute      | EQ        | MembershipCredential",
            "attribute      | IS_ANY_OF | Other,AccessAuthorizationCredential",
            "attribute      | EQ        | FederatedCatalogCredential",
            "attribute      | EQ        | DelegationCredential",
            "attribute      | EQ        | A,B",
            "attribute      | IS_ANY_OF | ','",
            "attribute      | NEQ       | Other",
            "catalogue      | NEQ       | active",
            "catalogue      | EQ        | yes",
            "authorization  | EQ        | yes",
            "authorization  | NEQ       | active",
            "dataSpace      | IS_NONE_OF | other",
            "country        | GT        | PL"})
    void aConditionThatMeansNothing_isNotSaved(String operand, Operator operator, String expected) {
        assertThat(engine.validate(use(is(PSNC + operand, operator, expected)).build()).failed()).isTrue();
    }

    @Test
    void anAuthorizationCoversTheOfferingsOfItsProvider() {
        assertThat(negotiate(authorization(PROVIDER, Map.of("offerings", List.of("other", OFFERING)))).succeeded()).isTrue();
        assertThat(negotiate(authorization(PROVIDER, Map.of("allOfferings", true))).succeeded()).isTrue();

        assertThat(negotiate(authorization(PROVIDER, Map.of("offerings", List.of("other")))).failed()).isTrue();
        assertThat(negotiate(authorization(PROVIDER, Map.of("allOfferings", false))).failed()).isTrue();
        assertThat(negotiate(authorization("did:web:another", Map.of("allOfferings", true))).failed()).isTrue();
        assertThat(negotiate(authorization("did:web:another", Map.of("offerings", List.of(OFFERING))),
                authorization(PROVIDER, Map.of("offerings", List.of("other")))).failed()).isTrue();
        assertThat(negotiate().failed()).isTrue();
    }

    @Test
    void aTransferIsCheckedAgainstItsAgreement() {
        var policy = use(is(PSNC + "authorization", EQ, "active")).build();

        assertThat(engine.evaluate(policy, transfer(authorization(PROVIDER, Map.of("offerings", List.of(OFFERING))))).succeeded()).isTrue();
        assertThat(engine.evaluate(policy, transfer(authorization(PROVIDER, Map.of("offerings", List.of("other"))))).failed()).isTrue();
        assertThat(engine.evaluate(policy, transfer()).failed()).isTrue();
    }

    @Test
    void withoutAKnownOffering_noAuthorizationCounts() {
        var consumer = agent(credential("MembershipCredential", MEMBER), authorization(PROVIDER, Map.of("allOfferings", true)));
        var policy = use(is(PSNC + "authorization", EQ, "active"));

        assertThat(inCatalog(policy, consumer).failed()).isTrue();
        assertThat(engine.evaluate(policy.target(OFFERING).build(), new ContractNegotiationPolicyContext(consumer)).failed()).isTrue();
    }

    @Test
    void anAlternativeIsMetByEitherSide() {
        var alternative = either(is(PSNC + "country", EQ, "PL"), is(PSNC + "authorization", EQ, "active"));

        assertThat(inCatalog(use(alternative), agent(credential("MembershipCredential", MEMBER))).succeeded()).isTrue();
        assertThat(inCatalog(use(alternative), agent(credential("MembershipCredential", Map.of("country", "DE")))).failed()).isTrue();
    }

    @Test
    void aMemberOfARecognisedDataSpace_isAdmittedOnlyWhereItIsNamed() {
        var foreign = agent(credential("MembershipCredential", Map.of("country", "PL", "dataSpace", "partner")));
        var partner = is(PSNC + "dataSpace", IS_ANY_OF, "partner, third");
        var third = is(PSNC + "dataSpace", EQ, "third");
        var poland = is(PSNC + "country", EQ, "PL");
        var members = is(PSNC + "membership", EQ, "active");

        assertThat(inCatalog(use(partner), foreign).succeeded()).isTrue();
        assertThat(inCatalog(use(either(members, partner)), foreign).succeeded()).isTrue();
        for (var policy : List.of(use(), use(poland), use(members), use(either(poland, third)), use(partner, members))) {
            assertThat(inCatalog(policy, foreign).failed()).isTrue();
        }

        when(trust.dataspaceId()).thenReturn(null);
        assertThat(inCatalog(use(poland), foreign).succeeded()).isTrue();
    }

    @Test
    void theStandardUsageTerms_areSavedAndDecideNothing() {
        var purpose = is(ODRL + "purpose", EQ, "https://w3id.org/dpv#ScientificResearch");
        var noRedistribution = Prohibition.Builder.newInstance().action(action("distribute")).build();
        var deletion = Duty.Builder.newInstance().action(action("delete")).constraint(is(ODRL + "dateTime", LEQ, "2099-01-01T00:00:00Z")).build();
        var member = agent(credential("MembershipCredential", MEMBER));

        for (var term : List.of(use(purpose), use().prohibition(noRedistribution), use().duty(deletion), use(either(purpose, purpose)),
                use(purpose, is(PSNC + "country", EQ, "PL")).prohibition(noRedistribution).duty(deletion))) {
            assertThat(engine.validate(term.build())).matches(Result::succeeded, "is saved");
            assertThat(inCatalog(term, member).succeeded()).isTrue();
        }
        assertThat(inCatalog(use(purpose, is(PSNC + "country", EQ, "DE")), member).failed()).isTrue();
        assertThat(inCatalog(use(either(purpose, is(PSNC + "country", EQ, "DE"))), member).failed()).isTrue();
    }

    @Test
    void aUsageTermInTheWrongPlace_isNotSaved() {
        var date = is(ODRL + "dateTime", LEQ, "2099-01-01T00:00:00Z");
        var notForThis = Prohibition.Builder.newInstance().action(action("use")).constraint(is(ODRL + "purpose", EQ, "x")).build();

        assertThat(engine.validate(use(date).build()).failed()).isTrue();
        assertThat(inCatalog(use(date), agent(credential("MembershipCredential", MEMBER))).failed()).isTrue();
        assertThat(engine.validate(use().prohibition(notForThis).build()).failed()).isTrue();
        assertThat(engine.validate(use().duty(Duty.Builder.newInstance().action(action("use")).constraint(date).build()).build()).failed()).isTrue();
    }

    @ParameterizedTest
    @ValueSource(strings = {"country", "memberOf", "assuranceLevel", "dataSpace", "catalogue", "authorization"})
    void anIshareConnector_refusesWhatNoCredentialOfItsDataSpaceStates(String operand, ServiceExtensionContext context, ObjectFactory factory) {
        var ishareBindings = new RuleBindingRegistryImpl();
        var ishare = new PolicyEngineImpl(new ScopeFilter(ishareBindings), new RuleValidator(ishareBindings));
        context.registerService(PolicyEngine.class, ishare);
        context.registerService(RuleBindingRegistry.class, ishareBindings);
        doReturn("ishare").when(context).getSetting(eq(CredentialProfile.SETTING), anyString());
        factory.constructInstance(PsncPolicyFunctionsExtension.class).initialize(context);

        assertThat(ishare.validate(use(is(PSNC + operand, EQ, "active")).build()).getFailureDetail()).contains("not available in the 'ishare'");
        assertThat(ishare.validate(use(is(PSNC + "attribute", EQ, "OtherCredential")).build()).succeeded()).isTrue();
    }

    private Result<Void> inCatalog(Policy.Builder policy, ParticipantAgent agent) {
        return engine.evaluate(policy.build(), new CatalogPolicyContext(agent));
    }

    private Result<Void> negotiate(VerifiableCredential... authorizations) {
        var policy = use(is(PSNC + "authorization", EQ, "active")).assigner(PROVIDER).target(OFFERING).build();
        assertThat(engine.validate(policy).succeeded()).isTrue();
        return engine.evaluate(policy, new ContractNegotiationPolicyContext(member(authorizations)));
    }

    private TransferProcessPolicyContext transfer(VerifiableCredential... authorizations) {
        var agreement = ContractAgreement.Builder.newInstance().id("agreement").providerId(PROVIDER).consumerId("did:web:consumer").assetId(OFFERING)
                .policy(Policy.Builder.newInstance().build()).build();
        return new TransferProcessPolicyContext(member(authorizations), agreement, Instant.now());
    }

    private static ParticipantAgent member(VerifiableCredential... others) {
        var credentials = new java.util.ArrayList<>(List.of(others));
        credentials.add(credential("MembershipCredential", MEMBER));
        return agent(credentials.toArray(VerifiableCredential[]::new));
    }

    private static VerifiableCredential authorization(String provider, Map<String, Object> data) {
        return credential("AccessAuthorizationCredential", Map.of("provider", provider, "data", data));
    }

    private static VerifiableCredential credential(String type, Map<String, Object> claims) {
        return VerifiableCredential.Builder.newInstance().type("VerifiableCredential").type(type)
                .issuer(new Issuer("did:web:issuer")).issuanceDate(Instant.now())
                .credentialSubject(CredentialSubject.Builder.newInstance().id("did:web:consumer").claims(claims).build()).build();
    }

    private static ParticipantAgent agent(VerifiableCredential... credentials) {
        return new ParticipantAgent("did:web:consumer", Map.of("vc", List.of(credentials)), Map.of());
    }

    private static Policy.Builder use(Constraint... constraints) {
        return Policy.Builder.newInstance().permission(
                Permission.Builder.newInstance().action(action("use")).constraints(List.of(constraints)).build());
    }

    private static Constraint either(Constraint... constraints) {
        return OrConstraint.Builder.newInstance().constraints(List.of(constraints)).build();
    }

    private static Action action(String name) {
        return Action.Builder.newInstance().type(ODRL + name).build();
    }

    private static AtomicConstraint is(String left, Operator operator, String right) {
        return AtomicConstraint.Builder.newInstance().leftExpression(new LiteralExpression(left))
                .operator(operator).rightExpression(new LiteralExpression(right)).build();
    }
}
