package pl.psnc.edc.dataspace;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.nimbusds.jose.JWSAlgorithm;
import com.nimbusds.jose.JWSHeader;
import com.nimbusds.jose.JWSObject;
import com.nimbusds.jose.Payload;
import com.nimbusds.jose.crypto.ECDSASigner;
import com.nimbusds.jose.jwk.Curve;
import com.nimbusds.jose.jwk.ECKey;
import com.nimbusds.jose.jwk.gen.ECKeyGenerator;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.CredentialSubject;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.Issuer;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.result.Result;
import org.eclipse.edc.token.TokenValidationServiceImpl;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.contains;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

/** The signed trusted issuer list (PTF 9.3) and its block list (7.3), from the published JWT to the decision on a credential. */
class TrustedIssuerListTest {

    private static final String URL = "https://hub/trusted-issuers/credential";
    private static final String AUTHORITY = "did:web:hub:governance";
    private static final Issuer HUB = new Issuer("did:web:hub", Map.of());
    private static final Issuer COMMUNITY = new Issuer("did:web:community", Map.of());
    private static final Issuer PARTNER = new Issuer("did:web:partner", Map.of());
    private static final String MEMBERSHIP = "MembershipCredential";
    private static final Duration HOUR = Duration.ofHours(1);

    private final InMemoryDataspaceDescriptionStore store = new InMemoryDataspaceDescriptionStore();
    private final Clock clock = mock();
    private final Monitor monitor = mock();
    private Instant now = Instant.parse("2027-01-10T12:00:00Z");
    private Result<String> published = Result.failure("the address answered 404");
    private int requests;
    private ECKey key;
    private DataspaceTrust trust;
    private TrustedIssuerListLoader loader;

    @BeforeEach
    void setUp() throws Exception {
        when(clock.instant()).thenAnswer(i -> now);
        key = new ECKeyGenerator(Curve.P_256).keyID(AUTHORITY + "#key-1").generate();
        start(URL);
    }

    @Test
    void replacesTheConfiguredIssuers_onceItIsLoaded() throws Exception {
        trust.register(HUB, "MembershipCredential");
        loader.run();
        assertThat(trust.getSupportedTypes(HUB)).containsExactly(MEMBERSHIP);
        assertThat(trust.dataspaceId()).isNull();

        publish(list(entry(COMMUNITY, null, MEMBERSHIP, "SoilCredential")));
        loader.run();

        assertThat(trust.getSupportedTypes(HUB)).isEmpty();
        assertThat(trust.getSupportedTypes(COMMUNITY)).containsExactlyInAnyOrder(MEMBERSHIP, "SoilCredential");
        assertThat(trust.dataspaceId()).isEqualTo("ceads");

        trust.update(new DataspaceDescription(null, null, List.of(new TrustedIssuer(HUB.id(), List.of(MEMBERSHIP))), null));
        assertThat(trust.getSupportedTypes(HUB)).isEmpty();
    }

    @Test
    void countsAnIssuerDuringItsAppointmentOnly() throws Exception {
        var entry = entry(COMMUNITY, null, MEMBERSHIP);
        entry.put("validFrom", "2027-01-10T13:00:00Z");
        entry.put("validUntil", "2027-01-10T14:00:00Z");
        publish(list(entry));
        loader.run();

        assertThat(trust.getSupportedTypes(COMMUNITY)).isEmpty();
        now = now.plus(HOUR);
        assertThat(trust.getSupportedTypes(COMMUNITY)).containsExactly(MEMBERSHIP);
        now = now.plus(HOUR);
        assertThat(trust.getSupportedTypes(COMMUNITY)).isEmpty();
    }

    @Test
    void isRefreshedWhenItIsDue_andAnIssuerRemovedFromItIsNoLongerTrusted() throws Exception {
        publish(list(entry(HUB, null, MEMBERSHIP), entry(COMMUNITY, null, MEMBERSHIP)));
        loader.run();
        now = now.plus(Duration.ofMinutes(59));
        publish(list(entry(HUB, null, MEMBERSHIP)));
        loader.run();
        assertThat(requests).isEqualTo(1);

        now = now.plus(Duration.ofMinutes(1));
        loader.run();

        assertThat(requests).isEqualTo(2);
        assertThat(trust.getSupportedTypes(HUB)).containsExactly(MEMBERSHIP);
        assertThat(trust.getSupportedTypes(COMMUNITY)).isEmpty();
    }

    @Test
    void survivesAnOutageForADay_thenNobodyIsTrustedUntilItIsBack() throws Exception {
        trust.register(HUB, MEMBERSHIP);
        publish(list(entry(HUB, null, MEMBERSHIP)));
        loader.run();
        var list = published;
        published = Result.failure("the address does not answer");

        now = now.plus(HOUR);
        loader.run();
        now = now.plus(Duration.ofMinutes(1));
        loader.run(); // repeated at once, reported once
        assertThat(requests).isEqualTo(3);
        verify(monitor, times(1)).warning(contains("does not answer"));
        assertThat(trust.issuerListProblem()).isEqualTo("the address does not answer");
        now = now.plus(Duration.ofHours(22));
        assertThat(trust.getSupportedTypes(HUB)).containsExactly(MEMBERSHIP);

        now = now.plus(HOUR);
        assertThat(trust.getSupportedTypes(HUB)).isEmpty();

        published = list;
        loader.run();
        assertThat(trust.getSupportedTypes(HUB)).containsExactly(MEMBERSHIP);
        assertThat(trust.issuerListProblem()).isNull();
    }

    @Test
    void isKeptOverARestart_butNotForAnotherSource() throws Exception {
        publish(list(entry(COMMUNITY, null, MEMBERSHIP)));
        loader.run();

        start(URL);
        assertThat(trust.getSupportedTypes(COMMUNITY)).containsExactly(MEMBERSHIP);

        start("https://other/list");
        assertThat(trust.getSupportedTypes(COMMUNITY)).isEmpty();
    }

    @Test
    void refusesAListOfAnybodyElse() throws Exception {
        publish(list(entry(HUB, null, MEMBERSHIP)));
        loader.run();
        now = now.plus(HOUR);
        var forged = list(entry(COMMUNITY, null, MEMBERSHIP));

        published = Result.success(sign(forged, new ECKeyGenerator(Curve.P_256).keyID("did:web:rogue#key-1").generate()));
        assertRefused("not signed with a key of " + AUTHORITY);
        published = Result.success(sign(forged, new ECKeyGenerator(Curve.P_256).keyID(AUTHORITY + "#key-1").generate()));
        assertRefused("");
        published = Result.success(sign(forged, new ECKeyGenerator(Curve.P_256).keyID(AUTHORITY + ".rogue#key-1").generate()));
        assertRefused("not signed with a key of " + AUTHORITY);
        published = Result.success("not a token");
        assertRefused("");
        forged.put("issuer", COMMUNITY.id());
        publish(forged);
        assertRefused("its issuer is not " + AUTHORITY);
        forged.put("issuer", AUTHORITY);
        forged.put("type", List.of("VerifiableCredential", MEMBERSHIP));
        publish(forged);
        assertRefused("not a TrustedIssuerListCredential");
    }

    @Test
    void refusesAnOlderList_andOneFromTheFuture() throws Exception {
        publish(list(entry(HUB, null, MEMBERSHIP)));
        loader.run();
        now = now.plus(HOUR);

        var other = list(entry(COMMUNITY, null, MEMBERSHIP));
        other.put("validFrom", "2027-01-09T12:00:00Z");
        publish(other);
        assertRefused("older than the list held here");
        other.put("validFrom", "2028-01-09T12:00:00Z");
        publish(other);
        assertRefused("published in the future");
    }

    @Test
    void refusesAListWithEntriesItCannotRead() throws Exception {
        publish(list(entry(HUB, null, MEMBERSHIP)));
        loader.run();
        now = now.plus(HOUR);

        publish(list(entry(COMMUNITY, null, "*")));
        assertRefused("lacks its DID or its credential types");
        publish(list(entry(COMMUNITY, null)));
        assertRefused("lacks its DID or its credential types");
        var endless = entry(COMMUNITY, null, MEMBERSHIP);
        endless.remove("validUntil");
        publish(list(endless));
        assertRefused("cannot be read");
        var unblocked = list(entry(COMMUNITY, null, MEMBERSHIP));
        subject(unblocked).remove("blockList");
        publish(unblocked);
        assertRefused("does not name its data space, issuers and blocked DIDs");
    }

    @Test
    void refusesTheCredentialsOfABlockedDid() throws Exception {
        assertThat(trust.check(membership(HUB, "did:web:rogue", "ceads")).succeeded()).isTrue();
        var list = list(entry(HUB, null, MEMBERSHIP, "SoilCredential"));
        subject(list).put("blockList", List.of("did:web:rogue"));
        publish(list);
        loader.run();

        assertThat(trust.check(membership(HUB, "did:web:rogue", "ceads")).getFailureDetail()).contains("block list");
        assertThat(trust.check(credential("SoilCredential", HUB, "did:web:rogue", Map.of())).failed()).isTrue();
        assertThat(trust.check(credential("SoilCredential", new Issuer("did:web:rogue", Map.of()), "did:web:member", Map.of())).failed()).isTrue();
        assertThat(trust.check(membership(HUB, "did:web:member", "ceads")).succeeded()).isTrue();
    }

    @ParameterizedTest
    @CsvSource({
            "did:web:hub,     ceads,   true",
            "did:web:hub,     ,        true",
            "did:web:hub,     partner, false",
            "did:web:partner, partner, true",
            "did:web:partner, ceads,   false",
            "did:web:partner, ,        false"})
    void anIssuerSpeaksForItsOwnDataSpaceOnly(String issuer, String dataSpace, boolean accepted) throws Exception {
        publish(list(entry(HUB, null, MEMBERSHIP), entry(PARTNER, "partner", MEMBERSHIP)));
        loader.run();

        assertThat(trust.check(membership(new Issuer(issuer, Map.of()), "did:web:member", dataSpace)).succeeded()).isEqualTo(accepted);
    }

    private void start(String url) {
        trust = new DataspaceTrust(null, null, store, clock);
        trust.followIssuerList(url, AUTHORITY, Duration.ofDays(1));
        loader = new TrustedIssuerListLoader(url, AUTHORITY, HOUR, trust, address -> {
            requests++;
            return published;
        }, new TokenValidationServiceImpl(), id -> {
            try {
                return Result.success(key.toPublicKey());
            } catch (Exception e) {
                return Result.failure(e.getMessage());
            }
        }, clock, monitor);
    }

    private void assertRefused(String why) {
        loader.run();
        assertThat(trust.issuerListProblem()).isNotNull().contains(why);
        assertThat(trust.getSupportedTypes(HUB)).containsExactly(MEMBERSHIP);
        assertThat(trust.getSupportedTypes(COMMUNITY)).isEmpty();
    }

    private void publish(Map<String, Object> credential) throws Exception {
        published = Result.success(sign(credential, key));
    }

    private static String sign(Map<String, Object> credential, ECKey key) throws Exception {
        var jws = new JWSObject(new JWSHeader.Builder(JWSAlgorithm.ES256).keyID(key.getKeyID()).build(), new Payload(new ObjectMapper().writeValueAsString(credential)));
        jws.sign(new ECDSASigner(key));
        return jws.serialize();
    }

    @SafeVarargs
    private Map<String, Object> list(Map<String, Object>... issuers) {
        var subject = new HashMap<String, Object>(Map.of("dataSpace", "ceads", "version", 1, "issuers", new ArrayList<>(List.of(issuers)), "blockList", List.of()));
        return new HashMap<>(Map.of("type", List.of("VerifiableCredential", TrustedIssuerList.TYPE), "issuer", AUTHORITY,
                "validFrom", now.toString(), "credentialSubject", subject));
    }

    @SuppressWarnings("unchecked")
    private static Map<String, Object> subject(Map<String, Object> list) {
        return (Map<String, Object>) list.get("credentialSubject");
    }

    private static Map<String, Object> entry(Issuer issuer, String dataSpace, String... types) {
        var entry = new HashMap<String, Object>(Map.of("did", issuer.id(), "name", "x", "population", "x", "credentialTypes", List.of(types),
                "validFrom", "2026-01-01T00:00:00Z", "validUntil", "2030-01-01T00:00:00Z"));
        if (dataSpace != null) {
            entry.put("dataSpace", dataSpace);
        }
        return entry;
    }

    private static VerifiableCredential membership(Issuer issuer, String holder, String dataSpace) {
        return credential(MEMBERSHIP, issuer, holder, dataSpace == null ? Map.of() : Map.of("dataSpace", dataSpace));
    }

    private static VerifiableCredential credential(String type, Issuer issuer, String holder, Map<String, Object> claims) {
        var subject = CredentialSubject.Builder.newInstance().id(holder).claims(new HashMap<>(claims));
        if (claims.isEmpty()) {
            subject.claim("country", "PL"); // a subject needs one
        }
        return VerifiableCredential.Builder.newInstance().type("VerifiableCredential").type(type).issuer(issuer).issuanceDate(Instant.EPOCH)
                .credentialSubject(subject.build()).build();
    }
}
