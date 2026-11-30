package pl.psnc.edc.extension.assetwrite;

import jakarta.json.Json;
import jakarta.json.JsonObject;
import org.eclipse.edc.jsonld.CachedDocumentRegistry;
import org.eclipse.edc.jsonld.TitaniumJsonLd;
import org.eclipse.edc.spi.monitor.ConsoleMonitor;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.io.StringReader;
import java.net.URI;

import static org.assertj.core.api.Assertions.assertThat;

class DefaultAssetContextTest {

    private static final String MANAGEMENT_V2 = "https://w3id.org/edc/connector/management/v2";
    private static final String EDC = "https://w3id.org/edc/v0.0.1/ns/";
    private static final String DCT_TITLE = "http://purl.org/dc/terms/title";
    private static final String DCAT_DISTRIBUTION = "http://www.w3.org/ns/dcat#distribution";

    private final DefaultAssetContext defaultContext = DefaultAssetContext.load();
    private final TitaniumJsonLd jsonLd = new TitaniumJsonLd(new ConsoleMonitor());

    @BeforeEach
    void setUp() throws Exception {
        jsonLd.registerCachedDocument(DefaultAssetContext.URL, resource(DefaultAssetContext.RESOURCE));
        // the stock contexts, as the runtime caches them (management/v2 imports the DSP ODRL profile)
        CachedDocumentRegistry.getDocuments().forEach(document -> jsonLd.registerCachedDocument(document.getContent().url(), document.getContent().resource()));
    }

    @Test
    void v5StringContext_expandsUnsentPrefixes() {
        var properties = expandedProperties("""
                ["%s"]""".formatted(MANAGEMENT_V2), "\"stac:version\": \"1.0.0\", \"edc:version\": \"2\",");

        assertThat(properties).containsKeys(DCT_TITLE, DCAT_DISTRIBUTION, EDC + "name", EDC + "version", "https://stacspec.org/terms/version");
        assertThat(properties.getJsonArray(DCAT_DISTRIBUTION).getJsonObject(0)).containsKey(DCT_TITLE);
    }

    @Test
    void objectContext_keepsEdcVocabAndExpandsPrefixes() {
        var properties = expandedProperties("""
                {"@vocab": "%s"}""".formatted(EDC));

        assertThat(properties).containsKeys(DCT_TITLE, DCAT_DISTRIBUTION, EDC + "name");
    }

    @Test
    void objectContextWithoutVocab_stillGetsEdcVocab() {
        var properties = expandedProperties("""
                {"edc": "%s"}""".formatted(EDC));

        assertThat(properties).containsKeys(DCT_TITLE, EDC + "name");
    }

    @Test
    void userDefinitionWins_inObjectAndArray() {
        var redefined = "https://example.org/terms/";

        assertThat(expandedProperties("""
                {"@vocab": "%s", "dct": "%s"}""".formatted(EDC, redefined))).containsKey(redefined + "title");
        assertThat(expandedProperties("""
                ["%s", {"dct": "%s"}]""".formatted(MANAGEMENT_V2, redefined))).containsKey(redefined + "title");
    }

    @Test
    void otherUserPrefixes_areKept() {
        assertThat(expandedProperties("""
                ["%s", {"ex": "https://example.org/"}]""".formatted(MANAGEMENT_V2), "\"ex:extra\": \"x\","))
                .containsKeys("https://example.org/extra", DCT_TITLE);
    }

    @Test
    void noContext_isLeftAsIs() {
        var asset = Json.createObjectBuilder().add("@type", "Asset").build();

        assertThat(defaultContext.apply(asset)).isEqualTo(asset);
    }

    @Test
    void v5ArrayStaysStringsOnly() {
        var context = defaultContext.apply(asset("[\"%s\"]".formatted(MANAGEMENT_V2), "")).getJsonArray("@context");

        assertThat(context.getString(0)).isEqualTo(DefaultAssetContext.URL);
        assertThat(context.getString(1)).isEqualTo(MANAGEMENT_V2);
    }

    @Test
    void isAssetWrite_onlyCreateAndUpdateOfAssets() {
        assertThat(AssetContextFilter.isAssetWrite("POST", "v5beta/participants/p/assets")).isTrue();
        assertThat(AssetContextFilter.isAssetWrite("PUT", "v5beta/participants/p1/assets/")).isTrue();
        assertThat(AssetContextFilter.isAssetWrite("POST", "v5beta/participants/p/assets/request")).isFalse();
        assertThat(AssetContextFilter.isAssetWrite("GET", "v5beta/participants/p/assets")).isFalse();
        assertThat(AssetContextFilter.isAssetWrite("POST", "v5beta/participants/p/policydefinitions")).isFalse();
    }

    private JsonObject expandedProperties(String context) {
        return expandedProperties(context, "");
    }

    private JsonObject expandedProperties(String context, String extraProperty) {
        var expanded = jsonLd.expand(defaultContext.apply(asset(context, extraProperty))).orElseThrow(f -> new AssertionError(f.getFailureDetail()));
        return expanded.getJsonArray(EDC + "properties").getJsonObject(0);
    }

    private static JsonObject asset(String context, String extraProperty) {
        var json = """
                {
                  "@context": %s,
                  "@type": "Asset",
                  "@id": "a1",
                  "properties": {
                    %s
                    "name": "Sentinel items",
                    "dct:title": "Sentinel",
                    "dcat:distribution": [{"@id": "stac-items", "dct:title": "STAC items"}]
                  },
                  "dataAddress": {"@type": "DataAddress", "type": "HttpData", "baseUrl": "https://example.org"}
                }""".formatted(context, extraProperty);
        return Json.createReader(new StringReader(json)).readObject();
    }

    private static URI resource(String name) throws Exception {
        return DefaultAssetContextTest.class.getClassLoader().getResource(name).toURI();
    }
}
