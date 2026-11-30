package pl.psnc.edc.extension.assetwrite;

import jakarta.json.Json;
import jakarta.json.JsonObject;
import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;

class AssetContextFilterTest {

    private final AssetContextFilter filter = new AssetContextFilter(DefaultAssetContext.load());
    private final JsonObject body = Json.createObjectBuilder().add("@id", "mine").add("name", "n").build();

    @Test
    void create_dropsRequestedId() {
        for (var path : new String[]{"v5beta/participants/p/assets", "v5beta/participants/p/contractdefinitions/", "v5beta/participants/p/policydefinitions"}) {
            assertThat(filter.prepare("POST", path, body)).doesNotContainKey("@id").containsKey("name");
        }
    }

    @Test
    void update_keepsId() {
        assertThat(filter.prepare("PUT", "v5beta/participants/p/assets", body)).containsEntry("@id", Json.createValue("mine"));
        assertThat(filter.prepare("PUT", "v5beta/participants/p/contractdefinitions", body)).containsKey("@id");
    }

    @Test
    void queryAndOtherPosts_keepId() {
        assertThat(filter.prepare("POST", "v5beta/participants/p/assets/request", body)).containsKey("@id");
        assertThat(filter.prepare("POST", "v5beta/participants/p/contractnegotiations", body)).containsKey("@id");
    }

    @Test
    void assetWrite_mirrorsNameAndTitle() {
        var named = Json.createObjectBuilder().add("properties", Json.createObjectBuilder().add("name", "n")).build();
        var titled = Json.createObjectBuilder().add("properties", Json.createObjectBuilder().add("dct:title", "t")).build();
        var both = Json.createObjectBuilder().add("properties", Json.createObjectBuilder().add("name", "n").add("dct:title", "t")).build();
        assertThat(AssetContextFilter.mirrorTitle(named).getJsonObject("properties").getString("dct:title")).isEqualTo("n");
        assertThat(AssetContextFilter.mirrorTitle(titled).getJsonObject("properties").getString("name")).isEqualTo("t");
        assertThat(AssetContextFilter.mirrorTitle(both)).isEqualTo(both);
    }

    private static JsonObject assetWith(String dataAddressFields) {
        return Json.createReader(new java.io.StringReader("{\"dataAddress\": {\"type\": \"HttpData\"" + dataAddressFields + "}}")).readObject();
    }

    private static String downloadable(JsonObject asset) {
        return asset.getJsonObject("dataAddress").getString("baseUrlDownloadable", null);
    }

    @Test
    void assetWrite_withoutBaseUrl_isNotDownloadable() {
        assertThat(downloadable(AssetContextFilter.fillBaseUrlDownloadable(assetWith("")))).isEqualTo("false");
        assertThat(downloadable(AssetContextFilter.fillBaseUrlDownloadable(assetWith(", \"baseUrl\": \" \"")))).isEqualTo("false");
    }

    @Test
    void assetWrite_withBaseUrl_staysAsItIs() {
        for (var field : new String[]{"\"baseUrl\"", "\"edc:baseUrl\"", "\"https://w3id.org/edc/v0.0.1/ns/baseUrl\""}) {
            var asset = assetWith(", " + field + ": \"https://x.example\"");
            assertThat(AssetContextFilter.fillBaseUrlDownloadable(asset)).isEqualTo(asset);
        }
    }

    @Test
    void assetWrite_keepsAFlagTheClientSent() {
        for (var flag : new String[]{"true", "false"}) {
            assertThat(downloadable(AssetContextFilter.fillBaseUrlDownloadable(assetWith(", \"baseUrlDownloadable\": \"" + flag + "\"")))).isEqualTo(flag);
            assertThat(downloadable(AssetContextFilter.fillBaseUrlDownloadable(
                    assetWith(", \"baseUrl\": \"https://x.example\", \"baseUrlDownloadable\": \"" + flag + "\"")))).isEqualTo(flag);
        }
    }

    @Test
    void create_andUpdate_fillTheFlag_otherPostsDoNot() {
        var noBaseUrl = assetWith("");
        assertThat(downloadable(filter.prepare("POST", "v5beta/participants/p/assets", noBaseUrl))).isEqualTo("false");
        assertThat(downloadable(filter.prepare("PUT", "v5beta/participants/p/assets", noBaseUrl))).isEqualTo("false");
        assertThat(filter.prepare("POST", "v5beta/participants/p/contractdefinitions", noBaseUrl)).isEqualTo(noBaseUrl);
    }

    private static final String DCT_TITLE = "http://purl.org/dc/terms/title";

    private JsonObject query(Object context, String sortField, String... operands) {
        var criteria = Json.createArrayBuilder();
        for (var operand : operands) {
            criteria.add(Json.createObjectBuilder().add("@type", "Criterion").add("operandLeft", operand).add("operator", "=").add("operandRight", "x"));
        }
        var query = Json.createObjectBuilder().add("@type", "QuerySpec").add("sortField", sortField).add("filterExpression", criteria);
        if (context instanceof JsonObject object) {
            query.add("@context", Json.createArrayBuilder().add("https://w3id.org/edc/connector/management/v2").add(object));
        }
        return query.build();
    }

    private static String operand(JsonObject query, int index) {
        return query.getJsonArray("filterExpression").getJsonObject(index).getString("operandLeft");
    }

    @Test
    void assetQuery_expandsCompactKeysInFilterAndSort() {
        for (var path : new String[]{"v5beta/participants/p/assets/request", "v5beta/participants/p/assets/request/"}) {
            var prepared = filter.prepare("POST", path, query(null, "dct:title", "dct:title", "edc:name"));
            assertThat(prepared.getString("sortField")).isEqualTo(DCT_TITLE);
            assertThat(operand(prepared, 0)).isEqualTo(DCT_TITLE);
            assertThat(operand(prepared, 1)).isEqualTo("https://w3id.org/edc/v0.0.1/ns/name");
        }
    }

    @Test
    void assetQuery_leavesEverythingElseAlone() {
        var untouched = new String[]{"id", "name", "*", "datasets.id", DCT_TITLE, "'" + DCT_TITLE + "'", "properties.'x'", "urn:x:y", "nope:term"};
        var prepared = filter.prepare("POST", "v5beta/participants/p/assets/request", query(null, "id", untouched));
        for (var i = 0; i < untouched.length; i++) {
            assertThat(operand(prepared, i)).isEqualTo(untouched[i]);
        }
        assertThat(prepared.getString("sortField")).isEqualTo("id");
    }

    @Test
    void assetQuery_usesThePrefixesOfTheRequestContext() {
        var context = Json.createObjectBuilder().add("my", "https://example.org/ns/").add("dct", "https://example.org/own/").build();
        var prepared = filter.prepare("POST", "v5beta/participants/p/assets/request", query(context, "my:rank", "my:rank", "dct:title"));
        assertThat(prepared.getString("sortField")).isEqualTo("https://example.org/ns/rank");
        assertThat(operand(prepared, 1)).isEqualTo("https://example.org/own/title");
    }

    @Test
    void otherQueries_areNotRewritten() {
        assertThat(filter.prepare("POST", "v5beta/participants/p/contractnegotiations/request", query(null, "dct:title", "dct:title"))).isEqualTo(query(null, "dct:title", "dct:title"));
    }

    @Test
    void countQueries_areRewrittenLikeTheListQuery() {
        var prepared = filter.prepare("POST", "v5beta/participants/p/assets/request/count", query(null, "id", "dct:title"));
        assertThat(operand(prepared, 0)).isEqualTo(DCT_TITLE);
    }

    private static final String PRIVATE_NAME = "privateProperties.'https://w3id.org/edc/v0.0.1/ns/name'";

    @Test
    void policyAndContractDefinitionQueries_mapNameToThePrivateName() {
        for (var path : new String[]{"v5beta/participants/p/policydefinitions/request", "v5beta/participants/p/contractdefinitions/request/count"}) {
            var prepared = filter.prepare("POST", path, query(null, "name", "name", "edc:name", "privateProperties.name", "privateProperties.edc:name", "id", "createdAt", "dct:title"));
            assertThat(prepared.getString("sortField")).isEqualTo(PRIVATE_NAME);
            for (var i = 0; i < 4; i++) {
                assertThat(operand(prepared, i)).isEqualTo(PRIVATE_NAME);
            }
            assertThat(operand(prepared, 4)).isEqualTo("id");
            assertThat(operand(prepared, 5)).isEqualTo("createdAt");
            assertThat(operand(prepared, 6)).isEqualTo(DCT_TITLE);
        }
    }

    @Test
    void assetQuery_doesNotMapNameToThePrivateName() {
        assertThat(operand(filter.prepare("POST", "v5beta/participants/p/assets/request", query(null, "name", "name", "edc:name")), 1)).isEqualTo("https://w3id.org/edc/v0.0.1/ns/name");
    }

    @Test
    void assetQuery_makesLikeCaseInsensitive() {
        var criteria = Json.createArrayBuilder()
                .add(Json.createObjectBuilder().add("operandLeft", "dct:title").add("operator", "like").add("operandRight", "%x%"))
                .add(Json.createObjectBuilder().add("operandLeft", "dct:title").add("operator", "=").add("operandRight", "X"))
                .build();
        var query = Json.createObjectBuilder().add("filterExpression", criteria).build();

        var prepared = filter.prepare("POST", "v5beta/participants/p/assets/request", query).getJsonArray("filterExpression");

        assertThat(prepared.getJsonObject(0).getString("operator")).isEqualTo("ilike");
        assertThat(prepared.getJsonObject(1).getString("operator")).isEqualTo("=");
    }
}
