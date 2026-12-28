package pl.psnc.edc.dataspace;

import org.eclipse.edc.iam.verifiablecredentials.spi.model.Issuer;
import org.eclipse.edc.spi.result.Result;
import org.junit.jupiter.api.Test;
import pl.psnc.edc.dataspace.ClaimVocabulary.Claim;
import pl.psnc.edc.dataspace.ClaimVocabulary.CredentialClaims;

import java.io.IOException;
import java.time.Clock;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Set;

import static java.nio.charset.StandardCharsets.UTF_8;
import static java.util.stream.Collectors.toMap;
import static org.assertj.core.api.Assertions.assertThat;

class ClaimVocabularyTest {

    // iSHARE's schemas as published on 2026-12-28
    private static final String ISHARE = "https://schemas.ishare.eu/v3/";

    private final DataspaceTrust trust = new DataspaceTrust(null, null, new InMemoryDataspaceDescriptionStore(), Clock.systemUTC());
    private final Map<String, String> published = new java.util.HashMap<>();
    private final List<String> read = new ArrayList<>();
    private final ClaimVocabulary vocabulary = new ClaimVocabulary(trust, Set.of("TrustedParticipantCredential"), this::read, Clock.systemUTC());

    @Test
    void readsTheClaimsOfRealIShareSchemas_acrossTheirFiles() {
        trust(new TrustedIssuer("did:web:ishare", List.of("TrustedParticipantCredential", "PartyIdCredential"), Map.of(
                "TrustedParticipantCredential", ISHARE + "trusted-participant/schema.json", "PartyIdCredential", ISHARE + "party-id/schema.json")));

        var credentials = vocabulary.credentials().stream().collect(toMap(CredentialClaims::type, c -> c));
        var claims = claims(credentials.get("TrustedParticipantCredential"));

        assertThat(claims.get("name").values()).isEmpty();
        assertThat(claims.get("dataspaces.roles.type").list()).isTrue();
        assertThat(claims.get("frameworks.roles.loa").values()).containsExactly("low", "substantial", "high", "not-applicable");
        assertThat(claims).doesNotContainKey("id");
        assertThat(credentials.get("TrustedParticipantCredential").requested()).isTrue();
        assertThat(credentials.get("PartyIdCredential").requested()).isFalse();
        assertThat(claims(credentials.get("PartyIdCredential"))).containsOnlyKeys("name", "alsoKnownAs.identifier", "alsoKnownAs.type");

        var before = read.size();
        vocabulary.credentials();
        assertThat(read).as("schemas are kept for an hour").hasSize(before);
    }

    @Test
    void survivesSchemasThatReferToThemselves_andStaysOnTheirServer() {
        published.put("https://hub/a", """
                {"properties": {"credentialSubject": {"$ref": "#/$defs/node"}},
                 "$defs": {"node": {"properties": {"name": {"type": "string"}, "child": {"$ref": "#/$defs/node"},
                           "elsewhere": {"$ref": "https://other/b"}, "strange name": {"type": "string"}}}}}""");
        published.put("https://other/b", "{\"type\": \"string\"}");
        trust(new TrustedIssuer("did:web:hub", List.of("A"), Map.of("A", "https://hub/a")));

        assertThat(claims(vocabulary.credentials().get(0))).containsOnlyKeys("name");
        assertThat(read).containsOnly("https://hub/a");
    }

    @Test
    void readsASchemaOfTheSubjectAlone_namedInTheConfiguration() {
        published.put("https://hub/m", "{\"properties\": {\"level\": {\"anyOf\": [{\"const\": \"a\"}, {\"enum\": [\"b\"]}]}, \"active\": {\"type\": \"boolean\"}}}");
        trust.register(new Issuer("did:web:hub", Map.of("schemaUrls", Map.of("M", "https://hub/m"))), "M");
        trust.register(new Issuer("did:web:anyone", Map.of()), "*");

        var credentials = vocabulary.credentials();

        assertThat(credentials).extracting(CredentialClaims::type).containsExactly("M");
        assertThat(claims(credentials.get(0)).get("level").values()).containsExactly("a", "b");
        assertThat(claims(credentials.get(0)).get("active").values()).containsExactly("true", "false");
    }

    @Test
    void saysWhyClaimsAreNotKnown() {
        trust(new TrustedIssuer("did:web:hub", List.of("Gone", "None"), Map.of("Gone", "https://hub/gone")));

        assertThat(vocabulary.credentials()).extracting(CredentialClaims::problem)
                .containsExactly("Could not read the schema: the address answered 404", "The trusted issuer list names no schema for this type");
    }

    private void trust(TrustedIssuer issuer) {
        trust.update(new DataspaceDescription(null, null, List.of(issuer), null));
    }

    private static Map<String, Claim> claims(CredentialClaims credential) {
        assertThat(credential.problem()).isNull();
        return credential.claims().stream().collect(toMap(Claim::path, claim -> claim));
    }

    private Result<String> read(String url) {
        read.add(url);
        if (url.startsWith(ISHARE) && !url.contains("/common/")) {
            try (var schema = getClass().getResourceAsStream("/schemas/" + url.substring(ISHARE.length()).split("/")[0] + ".json")) {
                return Result.success(new String(schema.readAllBytes(), UTF_8));
            } catch (IOException e) {
                throw new IllegalStateException(e);
            }
        }
        return published.containsKey(url) ? Result.success(published.get(url)) : Result.failure("the address answered 404");
    }
}
