package com.psnc.connector.policy.functions;

import org.eclipse.edc.connector.controlplane.contract.spi.policy.ContractNegotiationPolicyContext;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.CredentialSubject;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.Issuer;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential;
import org.eclipse.edc.participant.spi.ParticipantAgent;
import org.eclipse.edc.policy.model.Action;
import org.eclipse.edc.policy.model.Operator;
import org.eclipse.edc.policy.model.Permission;
import org.eclipse.edc.policy.model.Prohibition;
import org.eclipse.edc.policy.model.Rule;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.junit.jupiter.params.provider.ValueSource;

import java.time.Instant;
import java.util.List;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.mock;

class ClaimConstraintFunctionTest {

    private static final String CLAIM = "https://w3id.org/psnc/policy/v1/claim/";
    private static final String OURS = "https://ds.test/ours";
    private static final String TYPE = "TrustedParticipantCredential";
    private static final Rule PERMISSION = Permission.Builder.newInstance().action(Action.Builder.newInstance().type("use").build()).build();
    private static final Rule PROHIBITION = Prohibition.Builder.newInstance().action(Action.Builder.newInstance().type("use").build()).build();

    // the shape of an iSHARE credential: a role here and another one in somebody else's data space
    private final Map<String, Object> claims = Map.of(
            "name", "PSNC, Poznan",
            "additionalInfo", Map.of("countriesOfOperation", List.of("PL", "DE"), "publiclyPublishable", true),
            "https://schemas.ishare.eu/vocab#dataspaces", List.of(
                    Map.of("id", OURS, "roles", List.of(Map.of("type", "ServiceProvider"))),
                    Map.of("id", "https://ds.test/other", "roles", List.of(Map.of("type", "FederatedCatalog")))));

    private final ClaimConstraintFunction<Rule, ContractNegotiationPolicyContext> function = new ClaimConstraintFunction<>(() -> OURS, mock(), false);

    @ParameterizedTest
    @CsvSource(delimiter = '|', value = {
            "name                                | EQ         | PSNC, Poznan    | true",
            "name                                | NEQ        | PSNC, Poznan    | false",
            "additionalInfo.countriesOfOperation | IS_ANY_OF  | PL,FR           | true",
            "additionalInfo.countriesOfOperation | IS_NONE_OF | FR, ES          | true",
            "additionalInfo.countriesOfOperation | IN         | PL              | false",
            "additionalInfo.countriesOfOperation | IN         | PL, DE, FR      | true",
            "additionalInfo.publiclyPublishable  | EQ         | true            | true",
            "dataspaces.roles.type               | IS_ANY_OF  | ServiceProvider | true",
            "dataspaces.roles.type               | IS_ANY_OF  | FederatedCatalog | false",
            "dataspaces.id                       | IS_ANY_OF  | https://ds.test/other | true"})
    void comparesTheClaim(String path, Operator operator, String expected, boolean satisfied) {
        assertThat(function.evaluate(CLAIM + TYPE + "/" + path, operator, expected, PERMISSION, participantWith(TYPE))).isEqualTo(satisfied);
    }

    @Test
    void withoutTheClaim_aPermissionIsNotGiven_andAProhibitionApplies() {
        for (var context : List.of(participantWith("OtherCredential"), participantWith("Another" + TYPE))) {
            assertThat(function.evaluate(CLAIM + TYPE + "/name", Operator.NEQ, "x", PERMISSION, context)).isFalse();
            assertThat(function.evaluate(CLAIM + TYPE + "/name", Operator.EQ, "x", PROHIBITION, context)).isTrue();
            assertThat(context.getProblems()).isNotEmpty();
        }
        assertThat(function.evaluate(CLAIM + TYPE + "/additionalInfo", Operator.NEQ, "x", PERMISSION, participantWith(TYPE))).isFalse();
    }

    @ParameterizedTest
    @ValueSource(strings = {"", "name", "Type", "Type/", "/name", "Type/a..b", "Type/a b", "Type/a/b", "Type/.a"})
    void rejectsAMalformedName_insteadOfIgnoringIt(String reference) {
        assertThat(function.canHandle(CLAIM + reference)).isTrue();
        assertThat(function.validate(CLAIM + reference, Operator.EQ, "x", PERMISSION).failed()).isTrue();
    }

    @Test
    void rejectsWhatItCannotCompare() {
        var claim = CLAIM + TYPE + "/name";
        assertThat(function.validate(claim, Operator.GT, "x", PERMISSION).failed()).isTrue();
        assertThat(function.validate(claim, Operator.IS_ANY_OF, " , ", PERMISSION).failed()).isTrue();
        assertThat(function.validate(claim, Operator.IS_ANY_OF, List.of("x"), PERMISSION).failed()).isTrue();
        assertThat(function.canHandle("https://w3id.org/psnc/policy/v1/purpose")).isFalse();
    }

    private ContractNegotiationPolicyContext participantWith(String type) {
        var subject = CredentialSubject.Builder.newInstance().id("did:web:participant");
        claims.forEach(subject::claim);
        var credential = VerifiableCredential.Builder.newInstance().type("VerifiableCredential").type(type)
                .issuer(new Issuer("did:web:issuer")).issuanceDate(Instant.now()).credentialSubject(subject.build()).build();
        return new ContractNegotiationPolicyContext(new ParticipantAgent("did:web:participant", Map.of("vc", List.of(credential)), Map.of()));
    }
}
