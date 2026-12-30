package pl.psnc.edc.dataspace;

import org.eclipse.edc.iam.verifiablecredentials.spi.model.Issuer;
import org.junit.jupiter.api.Test;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.List;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class DataspaceTrustTest {

    private static final Issuer HUB = new Issuer("did:web:hub", Map.of());
    private static final Issuer ISHARE = new Issuer("did:web:ishare", Map.of());

    private final InMemoryDataspaceDescriptionStore store = new InMemoryDataspaceDescriptionStore();
    private Instant now = Instant.EPOCH;
    private final Clock clock = new Clock() {
        @Override
        public ZoneOffset getZone() {
            return ZoneOffset.UTC;
        }

        @Override
        public Clock withZone(java.time.ZoneId zone) {
            return this;
        }

        @Override
        public Instant instant() {
            return now;
        }
    };
    private final DataspaceTrust trust = new DataspaceTrust("configured", "configured-role", store, clock);

    @Test
    void addsRuntimeIssuersToTheConfiguredOnes_andRemovesOnlyThem() {
        trust.register(HUB, "MembershipCredential");
        trust.update(description(null, null, new TrustedIssuer(HUB.id(), List.of("DataProcessorCredential")), new TrustedIssuer(ISHARE.id(), List.of("PartyIdCredential"))));

        assertThat(trust.getSupportedTypes(HUB)).containsExactlyInAnyOrder("MembershipCredential", "DataProcessorCredential");
        assertThat(trust.getSupportedTypes(ISHARE)).containsExactly("PartyIdCredential");

        trust.reset();

        assertThat(trust.getSupportedTypes(HUB)).containsExactly("MembershipCredential");
        assertThat(trust.getSupportedTypes(ISHARE)).isEmpty();
    }

    @Test
    void namesTheDataspaceFromTheDescription_whereItDoes() {
        assertThat(trust.dataspaceId()).isEqualTo("configured");

        trust.update(description("described", null));

        assertThat(trust.dataspaceId()).isEqualTo("described");
        assertThat(trust.catalogRole()).isEqualTo("configured-role");
    }

    @Test
    void seesAChangeMadeByAnotherReplica() {
        assertThat(trust.getSupportedTypes(ISHARE)).isEmpty();
        store.save(description(null, null, new TrustedIssuer(ISHARE.id(), List.of("PartyIdCredential"))).toJson());

        now = now.plus(Duration.ofSeconds(6));

        assertThat(trust.getSupportedTypes(ISHARE)).containsExactly("PartyIdCredential");
    }

    @Test
    void failsOnAnUnreadableStoredDescription() {
        store.save("{}");

        assertThatThrownBy(() -> trust.getSupportedTypes(HUB)).isInstanceOf(IllegalStateException.class);
    }

    private static DataspaceDescription description(String id, String role, TrustedIssuer... issuers) {
        return new DataspaceDescription(id, role, List.of(issuers), null);
    }
}
