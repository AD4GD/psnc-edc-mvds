package pl.psnc.edc.extension.federatedcatalogs;

import jakarta.json.Json;
import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;

class FederatedCatalogTest {

    @Test
    void validate_acceptsBothKinds() {
        var list = Json.createArrayBuilder()
                .add(Json.createObjectBuilder().add("name", "sage").add("type", "dsp")
                        .add("address", "https://fc.example/api/dsp/2025-1").add("id", "did:web:fc.example"))
                .add(Json.createObjectBuilder().add("name", "other-ds").add("type", "api-key")
                        .add("address", "https://other.example/api/catalog"))
                .build();

        assertThat(FederatedCatalog.validate(list).succeeded()).isTrue();
        assertThat(FederatedCatalog.parse(list)).extracting(FederatedCatalog::name).containsExactly("sage", "other-ds");
    }

    @Test
    void validate_rejectsBadEntries() {
        assertThat(failure(Json.createObjectBuilder().add("name", "Bad Name").add("type", "dsp").add("address", "https://x").add("id", "d")))
                .contains("name");
        assertThat(failure(Json.createObjectBuilder().add("name", "a").add("type", "ftp").add("address", "https://x"))).contains("type");
        assertThat(failure(Json.createObjectBuilder().add("name", "a").add("type", "api-key").add("address", "file:///etc"))).contains("address");
        var twice = Json.createObjectBuilder().add("name", "a").add("type", "api-key").add("address", "https://x").build();
        assertThat(FederatedCatalog.validate(Json.createArrayBuilder().add(twice).add(twice).build()).getFailureDetail()).contains("twice");
    }

    @Test
    void validate_labelsAreUniqueIgnoringCase() {
        var list = Json.createArrayBuilder()
                .add(Json.createObjectBuilder().add("name", "a").add("label", "CEADS Staging").add("type", "api-key").add("address", "https://x"))
                .add(Json.createObjectBuilder().add("name", "b").add("label", "ceads staging ").add("type", "api-key").add("address", "https://y"))
                .build();

        assertThat(FederatedCatalog.validate(list).getFailureDetail()).contains("label");
    }

    @Test
    void apiKeyRequestUrl_acceptsTheCatalogItsApiOrTheEndpoint() {
        var endpoint = "https://fc.example/api/catalog/v4/catalogs/request";
        for (var address : new String[]{"https://fc.example", "https://fc.example/", "https://fc.example/api/catalog", endpoint, endpoint + "/"}) {
            assertThat(new FederatedCatalog("a", null, "api-key", address, null).apiKeyRequestUrl()).as(address).isEqualTo(endpoint);
        }
    }

    @Test
    void validate_acceptsADspCatalogWithoutItsDid() {
        var list = Json.createArrayBuilder()
                .add(Json.createObjectBuilder().add("name", "a").add("type", "dsp").add("address", "https://fc.example"))
                .build();

        assertThat(FederatedCatalog.validate(list).succeeded()).isTrue();
        assertThat(FederatedCatalog.parse(list).get(0).hasId()).isFalse();
    }

    @Test
    void infoUrl_isNextToTheDspVersionEndpoint() {
        for (var address : new String[]{"https://fc.example", "https://fc.example/api/dsp", "https://fc.example/api/dsp/2025-1/"}) {
            assertThat(new FederatedCatalog("a", null, "dsp", address, null).infoUrl()).as(address)
                    .isEqualTo("https://fc.example/api/dsp/.well-known/federated-catalog");
        }
    }

    @Test
    void dspAddress_acceptsTheCatalogItsDspBaseOrTheEndpoint() {
        var endpoint = "https://fc.example/api/dsp/2025-1";
        for (var address : new String[]{"https://fc.example", "https://fc.example/", "https://fc.example/api/dsp", endpoint, endpoint + "/"}) {
            assertThat(new FederatedCatalog("a", null, "dsp", address, "did:web:fc").dspAddress()).as(address).isEqualTo(endpoint);
        }
    }

    @Test
    void apiKeySettings_matchCatalogNamesOnly() {
        assertThat(FederatedCatalog.API_KEY_SETTING.matcher(FederatedCatalog.apiKeySetting("other-ds")).matches()).isTrue();
        assertThat(FederatedCatalog.API_KEY_SETTING.matcher("federatedCatalogs.x.y.apiKey").matches()).isFalse();
        assertThat(FederatedCatalog.API_KEY_SETTING.matcher("edc.participant.id").matches()).isFalse();
    }

    private static String failure(jakarta.json.JsonObjectBuilder entry) {
        return FederatedCatalog.validate(Json.createArrayBuilder().add(entry).build()).getFailureDetail();
    }
}
