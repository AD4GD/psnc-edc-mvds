package psnc;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import jakarta.json.JsonObject;
import org.eclipse.edc.connector.controlplane.catalog.spi.Catalog;
import org.eclipse.edc.connector.controlplane.catalog.spi.CatalogRequestMessage;
import org.eclipse.edc.connector.controlplane.contract.spi.types.offer.ContractOffer;
import org.eclipse.edc.jsonld.spi.JsonLd;
import org.eclipse.edc.spi.EdcException;
import org.eclipse.edc.spi.message.Range;
import org.eclipse.edc.spi.message.RemoteMessageDispatcherRegistry;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.query.QuerySpec;
import org.eclipse.edc.spi.response.StatusResult;
import org.eclipse.edc.spi.result.Failure;
import org.eclipse.edc.transform.spi.TypeTransformerRegistry;
import org.jetbrains.annotations.NotNull;

import java.util.concurrent.CompletableFuture;

import static java.lang.String.format;
import static java.util.concurrent.CompletableFuture.completedFuture;
import static java.util.concurrent.CompletableFuture.failedFuture;
import static org.eclipse.edc.federatedcatalog.util.FederatedCatalogUtil.copy;
import static org.eclipse.edc.federatedcatalog.util.FederatedCatalogUtil.merge;
import static org.eclipse.edc.protocol.dsp.spi.type.Dsp2025Constants.DATASPACE_PROTOCOL_HTTP_V_2025_1;

/**
 * Copy of {@code PagingCatalogFetcher} with the protocol hardcode fixed:
 * uses {@code DATASPACE_PROTOCOL_HTTP_V_2025_1} instead of {@code CatalogConstants.DATASPACE_PROTOCOL}.
 */
public class Dsp2025PagingCatalogFetcher {
    private final RemoteMessageDispatcherRegistry dispatcherRegistry;
    private final Monitor monitor;
    private final ObjectMapper objectMapper;
    private final TypeTransformerRegistry transformerRegistry;
    private final JsonLd jsonLdService;

    public Dsp2025PagingCatalogFetcher(RemoteMessageDispatcherRegistry dispatcherRegistry, Monitor monitor, ObjectMapper objectMapper, TypeTransformerRegistry transformerRegistry, JsonLd jsonLdService) {
        this.dispatcherRegistry = dispatcherRegistry;
        this.monitor = monitor;
        this.objectMapper = objectMapper;
        this.transformerRegistry = transformerRegistry;
        this.jsonLdService = jsonLdService;
    }

    public @NotNull CompletableFuture<Catalog> fetch(CatalogRequestMessage catalogRequest, int from, int batchSize) {
        var range = new Range(from, from + batchSize);
        var rq = toBuilder(catalogRequest)
                .protocol(DATASPACE_PROTOCOL_HTTP_V_2025_1)  // Fixed: was CatalogConstants.DATASPACE_PROTOCOL
                .querySpec(QuerySpec.Builder.newInstance().range(range).build())
                .build();

        return dispatcherRegistry.dispatch(byte[].class, rq)
                .thenCompose(this::readCatalogFrom)
                .thenApply(catalog -> copy(catalog).build())
                .thenCompose(catalog -> {
                    var datasets = catalog.getDatasets();
                    if (datasets.size() >= batchSize) {
                        monitor.debug(format("Fetching next batch from %s to %s", from, from + batchSize));
                        return fetch(rq, range.getFrom() + batchSize, batchSize)
                                .thenApply(catalogChunk -> merge(catalog, catalogChunk));
                    } else {
                        return completedFuture(catalog);
                    }
                });
    }

    private CompletableFuture<Catalog> readCatalogFrom(StatusResult<byte[]> bytes) {
        if (bytes.failed()) {
            return CompletableFuture.failedFuture(new EdcException(bytes.getFailureDetail()));
        }
        try {
            var json = new String(bytes.getContent());
            var catalogJsonObject = objectMapper.readValue(json, JsonObject.class);
            return jsonLdService.expand(catalogJsonObject)
                    .compose(expandedJson -> transformerRegistry.transform(expandedJson, Catalog.class))
                    .map(CompletableFuture::completedFuture)
                    .orElse((Failure f) -> failedFuture(new EdcException(f.getFailureDetail())));
        } catch (JsonProcessingException e) {
            monitor.severe(() -> "Error parsing Catalog from bytes", e);
            return failedFuture(e);
        }
    }

    private CatalogRequestMessage.Builder toBuilder(CatalogRequestMessage catalogRequest) {
        return CatalogRequestMessage.Builder.newInstance()
                .counterPartyAddress(catalogRequest.getCounterPartyAddress())
                .counterPartyId(catalogRequest.getCounterPartyId());
    }
}
