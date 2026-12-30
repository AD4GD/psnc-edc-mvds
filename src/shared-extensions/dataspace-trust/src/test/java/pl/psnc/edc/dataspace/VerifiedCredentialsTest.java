package pl.psnc.edc.dataspace;

import org.eclipse.edc.iam.verifiablecredentials.spi.model.CredentialSubject;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.Issuer;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.RevocationServiceRegistry;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential;
import org.eclipse.edc.spi.EdcException;
import org.eclipse.edc.spi.result.Result;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.List;
import java.util.Map;
import java.util.Set;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.argThat;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

/** Whether the credentials a consumer once presented still count (PTF 10.5, 10.6). */
class VerifiedCredentialsTest {

    private static final String PROVIDER = "did:web:provider";
    private static final String CONSUMER = "did:web:consumer";
    private static final String MEMBERSHIP = "MembershipCredential";
    private static final String AUTHORIZATION = "AccessAuthorizationCredential";

    private final VerifiedCredentialStore store = new InMemoryVerifiedCredentialStore();
    private final DataspaceTrust trust = mock();
    private final RevocationServiceRegistry revocations = mock();
    private final Clock clock = mock();
    private Instant now = Instant.parse("2027-01-10T12:00:00Z");
    private VerifiedCredentials credentials;

    @BeforeEach
    void setUp() {
        when(clock.instant()).thenAnswer(i -> now);
        when(trust.getSupportedTypes(any())).thenReturn(Set.of(MEMBERSHIP, AUTHORIZATION));
        when(trust.check(any())).thenReturn(Result.success());
        when(revocations.getRevocationStatus(any())).thenReturn(Result.success(""));
        credentials = new VerifiedCredentials(store, trust, revocations, Set.of(MEMBERSHIP), Duration.ofHours(6), clock);
        credentials.record(PROVIDER, CONSUMER, List.of(credential("m-1", MEMBERSHIP)));
    }

    @Test
    void aConsumerThatNeverPresentedAnything_isUnknownRatherThanInvalid() {
        assertThat(credentials.stillValid(PROVIDER, "did:web:other")).isEmpty();
        assertThat(credentials.stillValid("did:web:other", CONSUMER)).isEmpty();
    }

    @Test
    void goodCredentials_stillCount() {
        assertThat(valid()).containsExactly("m-1");
    }

    @ParameterizedTest
    @ValueSource(strings = {"revocation", "suspension"})
    void aRevokedOrSuspendedMembership_ends(String purpose) {
        status("m-1", Result.success(purpose));

        assertThat(problem()).contains(CONSUMER, MEMBERSHIP, purpose);
    }

    @Test
    void membershipEndsWithItsPeriodItsIssuerAndABlockOfTheHolder() {
        now = Instant.parse("2028-01-10T12:00:00Z");
        assertThat(problem()).contains(MEMBERSHIP);

        now = Instant.parse("2027-01-10T12:00:00Z");
        when(trust.check(any())).thenReturn(Result.failure("on the block list"));
        assertThat(problem()).contains("on the block list");

        when(trust.check(any())).thenReturn(Result.success());
        when(trust.getSupportedTypes(any())).thenReturn(Set.of(AUTHORIZATION));
        assertThat(problem()).contains("not trusted");
    }

    @Test
    void anotherCredentialThatEnded_isLeftOutWhileMembershipCounts() {
        credentials.record(PROVIDER, CONSUMER, List.of(credential("a-1", AUTHORIZATION)));
        assertThat(valid()).containsExactlyInAnyOrder("m-1", "a-1");

        status("a-1", Result.success("revocation"));
        assertThat(valid()).containsExactly("m-1");
    }

    @Test
    void aRenewedMembership_takesTheOldOnesPlace() {
        credentials.record(PROVIDER, CONSUMER, List.of(credential("m-2", MEMBERSHIP)));
        status("m-1", Result.success("revocation"));

        assertThat(valid()).containsExactly("m-2");
    }

    @Test
    void anUnreachableStatusList_isToleratedForSixHoursSinceTheLastGoodStatus() {
        now = now.plus(Duration.ofHours(5));
        assertThat(valid()).hasSize(1);

        when(revocations.getRevocationStatus(any())).thenThrow(new EdcException("connection refused"));
        now = now.plus(Duration.ofHours(5));
        assertThat(valid()).hasSize(1);

        now = now.plus(Duration.ofHours(1));
        assertThat(problem()).contains("status unknown since 2027-01-10T17:00:00Z", "connection refused");
    }

    @Test
    void aLaterRequest_countsAsAGoodStatus() {
        when(revocations.getRevocationStatus(any())).thenReturn(Result.failure("404"));
        now = now.plus(Duration.ofHours(5));
        credentials.record(PROVIDER, CONSUMER, List.of(credential("m-1", MEMBERSHIP)));

        now = now.plus(Duration.ofHours(5));
        assertThat(valid()).hasSize(1);
    }

    @Test
    void expiredCredentials_areForgottenOnceTheHolderPresentsNewOnes() {
        now = Instant.parse("2028-01-10T12:00:00Z");
        credentials.record(PROVIDER, CONSUMER, List.of(credential("m-2", MEMBERSHIP)));

        assertThat(store.find(PROVIDER, CONSUMER)).extracting(VerifiedCredential::id).containsExactly("m-2");
    }

    @Test
    void credentialsWithoutAnId_areKeptApart() {
        credentials.record(PROVIDER, "did:web:other", List.of(credential(null, MEMBERSHIP), credential(null, AUTHORIZATION)));

        assertThat(store.find(PROVIDER, "did:web:other")).hasSize(2);
    }

    private List<String> valid() {
        return credentials.stillValid(PROVIDER, CONSUMER).orElseThrow().getContent().stream().map(VerifiableCredential::getId).toList();
    }

    private String problem() {
        return credentials.stillValid(PROVIDER, CONSUMER).orElseThrow().getFailureDetail();
    }

    private void status(String id, Result<String> status) {
        when(revocations.getRevocationStatus(argThat(credential -> credential != null && id.equals(credential.getId())))).thenReturn(status);
    }

    private VerifiableCredential credential(String id, String type) {
        return VerifiableCredential.Builder.newInstance().id(id).type("VerifiableCredential").type(type)
                .issuer(new Issuer("did:web:hub", Map.of())).issuanceDate(now.minusSeconds(60)).expirationDate(now.plus(Duration.ofDays(300)))
                .credentialSubject(CredentialSubject.Builder.newInstance().id(CONSUMER).claim("country", "PL").build()).build();
    }
}
