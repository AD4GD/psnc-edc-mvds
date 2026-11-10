package pl.psnc.edc.extension.assetwrite;

import jakarta.json.Json;
import org.eclipse.edc.jsonld.CachedDocumentRegistry;
import org.eclipse.edc.jsonld.TitaniumJsonLd;
import org.eclipse.edc.spi.monitor.ConsoleMonitor;
import org.eclipse.edc.validator.spi.Violation;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.io.StringReader;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;

class AssetDistributionValidatorTest {

    private static final String URLS = "{\\\"stac-items\\\": \\\"https://stac.example.org/items\\\", \\\"meta\\\": \\\"https://stac.example.org/meta.xml\\\"}";
    private static final String DISTRIBUTIONS = """
            [{"@id": "stac-items", "dct:title": "STAC items"}, {"@id": "meta", "dct:title": "Metadata"}]""";

    private final TitaniumJsonLd jsonLd = new TitaniumJsonLd(new ConsoleMonitor());
    private final AssetDistributionValidator validator = new AssetDistributionValidator();
    private String baseUrlField = "\"baseUrl\": \"https://stac.example.org\"";

    @BeforeEach
    void setUp() throws Exception {
        CachedDocumentRegistry.getDocuments().forEach(document -> jsonLd.registerCachedDocument(document.getContent().url(), document.getContent().resource()));
        jsonLd.registerCachedDocument(DefaultAssetContext.URL, getClass().getClassLoader().getResource(DefaultAssetContext.RESOURCE).toURI());
    }

    @Test
    void validAsset_passes() {
        assertThat(violations(DISTRIBUTIONS, "\"baseUrlDownloadable\": \"false\", \"distributionUrls\": \"%s\"".formatted(URLS))).isEmpty();
    }

    @Test
    void plainEdcAsset_passes() {
        assertThat(violations(null, "\"proxyPath\": \"true\"", "\"contenttype\": \"application/json\", \"version\": \"1.0\",")).isEmpty();
    }

    @Test
    void legacyKeysInProperties_passUntilTheMigration() {
        assertThat(violations(null, "", "\"metadata\": {}, \"baseUrl\": \"https://x.org\", \"proxyPath\": \"true\", \"proxyQueryParams\": \"true\",")).isEmpty();
    }

    @Test
    void distributionIds_missingInvalidOrDuplicate() {
        var messages = messages("""
                [{"dct:title": "no id"}, {"@id": "x/y"}, {"@id": "meta"}, {"@id": "meta"}]""", "\"distributionUrls\": \"%s\"".formatted(URLS));

        assertThat(messages).contains("distribution #1 has no @id",
                "distribution id \"x/y\" is invalid: allowed characters are A-Z a-z 0-9 . _ ~ : - (max 128)",
                "distribution id \"meta\" is used twice");
    }

    @Test
    void fieldsAddedByTheConnector_areRejected() {
        var messages = messages("""
                [{"@id": "meta", "dcat:accessURL": {"@id": "https://stac.example.org/meta.xml"}, "dct:format": "HttpData-PULL"}]""",
                "\"distributionUrls\": \"{\\\"meta\\\": \\\"https://stac.example.org/meta.xml\\\"}\"");

        assertThat(messages).containsExactlyInAnyOrder(
                "distribution \"meta\" must not contain dcat:accessURL: the connector adds it",
                "distribution \"meta\" must not contain dct:format: the connector adds it");
    }

    @Test
    void reservedProperties_areRejected() {
        var messages = violations(null, "", "\"baseUrlDownloadable\": \"true\", \"odrl:hasPolicy\": {},").stream().map(Violation::message).toList();

        assertThat(messages).containsExactlyInAnyOrder(
                "property \"baseUrlDownloadable\" is reserved and belongs in the dataAddress",
                "property \"odrl:hasPolicy\" is reserved");
    }

    @Test
    void distributionsAndUrls_mustMatch() {
        var messages = messages("""
                [{"@id": "stac-items"}, {"@id": "extra"}]""", "\"distributionUrls\": \"%s\"".formatted(URLS));

        assertThat(messages).containsExactlyInAnyOrder(
                "distribution \"extra\" has no URL in dataAddress.distributionUrls",
                "dataAddress.distributionUrls has \"meta\" with no matching dcat:distribution");
    }

    @Test
    void distributionUrls_mustBeAJsonObjectOfHttpUrls() {
        var expected = "dataAddress.distributionUrls is not a JSON object of id → http(s) URL";

        assertThat(messages(null, "\"distributionUrls\": \"not json\"")).containsExactly(expected);
        assertThat(messages(null, "\"distributionUrls\": \"{\\\"meta\\\": \\\"file:///etc/passwd\\\"}\"")).contains(expected);
        assertThat(messages(null, "\"distributionUrls\": \"{\\\"meta\\\": 1}\"")).contains(expected);
    }

    @Test
    void nothingToDownload_isRejected() {
        assertThat(messages(null, "\"baseUrlDownloadable\": \"false\""))
                .containsExactly("baseUrlDownloadable is false but there are no distributions: nothing to download");
    }

    @Test
    void assetWithoutBaseUrl_needsDistributions() {
        baseUrlField = "\"contentType\": \"application/json\"";
        assertThat(messages(DISTRIBUTIONS, "\"baseUrlDownloadable\": \"false\", \"distributionUrls\": \"%s\"".formatted(URLS))).isEmpty();
        assertThat(messages(null, "\"baseUrlDownloadable\": \"false\""))
                .containsExactly("the asset has no baseUrl and no distributions: nothing to download");
    }

    @Test
    void downloadableWithoutBaseUrl_isRejected() {
        baseUrlField = "\"baseUrl\": \" \"";
        assertThat(messages(DISTRIBUTIONS, "\"baseUrlDownloadable\": \"true\", \"distributionUrls\": \"%s\"".formatted(URLS)))
                .containsExactly("baseUrlDownloadable is true but there is no baseUrl");
    }

    @Test
    void flagValue_mustBeTrueOrFalse() {
        assertThat(messages(null, "\"baseUrlDownloadable\": \"yes\"")).containsExactly("baseUrlDownloadable must be \"true\" or \"false\"");
    }

    @Test
    void allViolations_areReportedTogether() {
        assertThat(messages("""
                [{"@id": "x/y"}]""", "\"baseUrlDownloadable\": \"maybe\"")).hasSize(3);
    }

    private List<String> messages(String distributions, String dataAddress) {
        return violations(distributions, dataAddress).stream().map(Violation::message).toList();
    }

    private List<Violation> violations(String distributions, String dataAddress) {
        return violations(distributions, dataAddress, "");
    }

    // a v3 request as clients send it, through the default context and the expansion the runtime applies
    private List<Violation> violations(String distributions, String dataAddress, String extraProperties) {
        var json = """
                {
                  "@context": ["https://w3id.org/edc/connector/management/v2"],
                  "@type": "Asset",
                  "@id": "asset-a",
                  "properties": {%s "name": "asset-a" %s},
                  "dataAddress": {"@type": "DataAddress", "type": "HttpData", %s %s}
                }""".formatted(extraProperties, distributions == null ? "" : ", \"dcat:distribution\": " + distributions,
                baseUrlField, dataAddress.isEmpty() ? "" : ", " + dataAddress);
        var request = DefaultAssetContext.load().apply(Json.createReader(new StringReader(json)).readObject());
        var expanded = jsonLd.expand(request).orElseThrow(f -> new AssertionError(f.getFailureDetail()));
        var result = validator.validate(expanded);
        return result.succeeded() ? List.of() : result.getFailure().getViolations();
    }
}
