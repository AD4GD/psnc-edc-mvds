package pl.psnc.edc.extension.dcatdistributions;

import org.eclipse.edc.connector.controlplane.asset.spi.domain.Asset;
import org.eclipse.edc.connector.controlplane.catalog.spi.DataService;
import org.eclipse.edc.connector.controlplane.catalog.spi.Distribution;
import org.eclipse.edc.jsonld.util.JacksonJsonLd;
import org.eclipse.edc.spi.monitor.ConsoleMonitor;
import org.eclipse.edc.spi.types.domain.DataAddress;
import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.eclipse.edc.jsonld.spi.PropertyAndTypeNames.DCAT_ACCESS_SERVICE_ATTRIBUTE;
import static org.eclipse.edc.jsonld.spi.PropertyAndTypeNames.DCAT_DISTRIBUTION_ATTRIBUTE;
import static org.eclipse.edc.jsonld.spi.PropertyAndTypeNames.DCT_FORMAT_ATTRIBUTE;
import static org.eclipse.edc.spi.constants.CoreConstants.EDC_NAMESPACE;
import static pl.psnc.edc.extension.dcatdistributions.SourceDistributionResolver.ACCESS_URL;
import static pl.psnc.edc.extension.dcatdistributions.SourceDistributionResolver.SOURCE_DISTRIBUTION;

class SourceDistributionResolverTest {

    private static final String DCT_TITLE = "http://purl.org/dc/terms/title";
    private static final String DSP_URL = "http://provider/api/dsp/2025-1";
    private static final String URLS = "{\"stac-items\": \"https://stac.example.org/items\", \"meta\": \"https://stac.example.org/meta.xml\"}";

    private final List<Distribution> generic = List.of(distribution("HttpData-PULL"), distribution("HttpData-PUSH"));
    private final SourceDistributionResolver resolver = new SourceDistributionResolver((protocol, asset) -> generic,
            JacksonJsonLd.createObjectMapper(), new ConsoleMonitor());

    @Test
    void withoutSourceDistributions_assetIsUntouched() {
        var asset = asset(null, Map.of());

        assertThat(resolver.getDistributions("dsp", asset)).isEqualTo(generic);
        assertThat(asset.getProperties()).doesNotContainKey(DCAT_DISTRIBUTION_ATTRIBUTE);
    }

    @Test
    void proxyFlags_arePublishedFromTheDataAddress_overAClientCopy() {
        var asset = asset(null, Map.of("proxyPath", "true"));
        asset.getProperties().put(EDC_NAMESPACE + "proxyQueryParams", "true");

        resolver.getDistributions("dsp", asset);

        assertThat(asset.getProperties())
                .containsEntry(EDC_NAMESPACE + "proxyPath", "true")
                .containsEntry(EDC_NAMESPACE + "proxyQueryParams", "false")
                .containsEntry(EDC_NAMESPACE + "baseUrlDownloadable", "true");
    }

    @Test
    void baseUrlDownloadable_genericEntriesPlusEachSourceTimesEachType() {
        var entries = resolve(asset(sources(), Map.of("distributionUrls", URLS)));

        assertThat(entries).hasSize(2 + 2 * 2);
        assertThat(entries).extracting(entry -> entry.get("@id")).containsExactly(null, null,
                "stac-items#HttpData-PULL", "stac-items#HttpData-PUSH", "meta#HttpData-PULL", "meta#HttpData-PUSH");
        var pull = entries.get(2);
        assertThat(pull).containsEntry(SOURCE_DISTRIBUTION, "stac-items")
                .containsEntry(DCT_FORMAT_ATTRIBUTE, Map.of("@id", "HttpData-PULL"))
                .containsEntry(ACCESS_URL, Map.of("@id", DSP_URL))
                .containsEntry(DCT_TITLE, List.of(Map.of("@value", "STAC items")))
                .containsKey(DCAT_ACCESS_SERVICE_ATTRIBUTE);
    }

    @Test
    void sourceFieldsAddedByTheConnector_areNotCopied() {
        var leaky = Map.<String, Object>of("@id", "stac-items", ACCESS_URL, Map.of("@id", "https://stac.example.org/items"));

        var entries = resolve(asset(List.of(leaky), Map.of("distributionUrls", URLS, "baseUrlDownloadable", "false")));

        assertThat(entries).allSatisfy(entry -> assertThat(entry.get(ACCESS_URL)).isEqualTo(Map.of("@id", DSP_URL)));
    }

    @Test
    void neitherFlag_onlySourceEntries() {
        var entries = resolve(asset(sources(), Map.of("distributionUrls", URLS, "baseUrlDownloadable", "false")));

        assertThat(entries).hasSize(4).allSatisfy(entry -> assertThat(entry).containsKey(SOURCE_DISTRIBUTION));
    }

    @Test
    void proxyPath_keepsGenericEntries() {
        var entries = resolve(asset(sources(), Map.of("distributionUrls", URLS, "baseUrlDownloadable", "false", "proxyPath", "true")));

        assertThat(entries).hasSize(6);
    }

    @Test
    void distributionWithoutUrl_isSkipped_andGenericEntriesAreTheFallback() {
        assertThat(resolve(asset(sources(), Map.of("distributionUrls", "{\"meta\": \"https://stac.example.org/meta.xml\"}", "baseUrlDownloadable", "false"))))
                .extracting(entry -> entry.get(SOURCE_DISTRIBUTION)).containsExactly("meta", "meta");
        assertThat(resolve(asset(sources(), Map.of("baseUrlDownloadable", "false"))))
                .hasSize(2).allSatisfy(entry -> assertThat(entry).doesNotContainKey(SOURCE_DISTRIBUTION));
    }

    @Test
    void singleStoredObject_isOneSource() {
        var entries = resolve(asset(sources().get(0), Map.of("distributionUrls", URLS, "baseUrlDownloadable", "false")));

        assertThat(entries).hasSize(2);
    }

    @Test
    void resolvingTheSameAssetTwice_givesTheSameEntries() {
        var asset = asset(sources(), Map.of("distributionUrls", URLS));
        var first = resolve(asset);

        assertThat(resolve(asset)).isEqualTo(first);
    }

    @SuppressWarnings("unchecked")
    private List<Map<String, Object>> resolve(Asset asset) {
        assertThat(resolver.getDistributions("dsp", asset)).isEqualTo(generic);
        return (List<Map<String, Object>>) asset.getProperties().get(DCAT_DISTRIBUTION_ATTRIBUTE);
    }

    private static List<Map<String, Object>> sources() {
        return List.of(
                Map.of("@id", "stac-items", DCT_TITLE, List.of(Map.of("@value", "STAC items"))),
                Map.of("@id", "meta", DCT_TITLE, List.of(Map.of("@value", "Metadata"))));
    }

    private static Asset asset(Object sources, Map<String, String> dataAddress) {
        var address = DataAddress.Builder.newInstance().type("HttpData").property(EDC_NAMESPACE + "baseUrl", "https://stac.example.org");
        dataAddress.forEach((key, value) -> address.property(EDC_NAMESPACE + key, value));
        var asset = Asset.Builder.newInstance().id("asset-a").dataAddress(address.build());
        if (sources != null) {
            asset.property(DCAT_DISTRIBUTION_ATTRIBUTE, sources);
        }
        return asset.build();
    }

    private static Distribution distribution(String format) {
        return Distribution.Builder.newInstance().format(format)
                .dataService(DataService.Builder.newInstance().id("connector").endpointUrl(DSP_URL).build())
                .build();
    }
}
