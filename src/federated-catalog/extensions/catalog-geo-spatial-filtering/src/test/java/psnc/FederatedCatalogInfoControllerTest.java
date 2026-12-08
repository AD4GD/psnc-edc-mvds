package psnc;

import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.entry;

class FederatedCatalogInfoControllerTest {

    @Test
    void describe_publishesTheDidAndBothEndpoints() {
        var info = FederatedCatalogInfoController.describe("did:web:fc-ih:authority", "https://fc.example.org/api/dsp/");

        assertThat(info).containsExactly(
                entry("participantId", "did:web:fc-ih:authority"),
                entry("dsp", "https://fc.example.org/api/dsp/2025-1"),
                entry("catalogApi", "https://fc.example.org/api/catalog/v4/catalogs/request"));
    }

    @Test
    void describe_leavesTheCatalogApiOutWhenDspIsPublishedElsewhere() {
        var info = FederatedCatalogInfoController.describe("did:web:fc", "https://fc.example.org/protocol");

        assertThat(info).containsOnlyKeys("participantId", "dsp").containsEntry("dsp", "https://fc.example.org/protocol/2025-1");
    }
}
