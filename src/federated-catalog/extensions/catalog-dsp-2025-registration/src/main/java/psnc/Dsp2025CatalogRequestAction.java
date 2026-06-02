package psnc;

import com.fasterxml.jackson.databind.ObjectMapper;
import org.eclipse.edc.catalog.spi.model.CatalogUpdateResponse;
import org.eclipse.edc.connector.controlplane.catalog.spi.Catalog;
import org.eclipse.edc.connector.controlplane.catalog.spi.CatalogRequestMessage;
import org.eclipse.edc.connector.controlplane.catalog.spi.DataService;
import org.eclipse.edc.connector.controlplane.catalog.spi.Dataset;
import org.eclipse.edc.crawler.spi.CrawlerAction;
import org.eclipse.edc.crawler.spi.model.UpdateRequest;
import org.eclipse.edc.crawler.spi.model.UpdateResponse;
import org.eclipse.edc.jsonld.spi.JsonLd;
import org.eclipse.edc.spi.message.RemoteMessageDispatcherRegistry;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.transform.spi.TypeTransformerRegistry;

import java.util.ArrayList;
import java.util.Objects;
import java.util.concurrent.CompletableFuture;
import java.util.stream.Collectors;

import static java.util.Optional.ofNullable;
import static java.util.concurrent.CompletableFuture.completedFuture;
import static org.eclipse.edc.federatedcatalog.util.FederatedCatalogUtil.copy;
import static org.eclipse.edc.protocol.dsp.spi.type.Dsp2025Constants.DATASPACE_PROTOCOL_HTTP_V_2025_1;

public class Dsp2025CatalogRequestAction implements CrawlerAction {
    private static final int INITIAL_OFFSET = 0;
    private static final int BATCH_SIZE = 100;
    private final Dsp2025PagingCatalogFetcher fetcher;

    public Dsp2025CatalogRequestAction(RemoteMessageDispatcherRegistry dispatcherRegistry, Monitor monitor,
                                       ObjectMapper objectMapper, TypeTransformerRegistry transformerRegistry,
                                       JsonLd jsonLdService) {
        fetcher = new Dsp2025PagingCatalogFetcher(dispatcherRegistry, monitor, objectMapper, transformerRegistry, jsonLdService);
    }

    @Override
    public CompletableFuture<UpdateResponse> apply(UpdateRequest request) {
        var catalogRequest = CatalogRequestMessage.Builder.newInstance()
                .protocol(DATASPACE_PROTOCOL_HTTP_V_2025_1)
                .counterPartyAddress(request.nodeUrl())
                .counterPartyId(request.nodeId())
                .build();

        return fetcher.fetch(catalogRequest, INITIAL_OFFSET, BATCH_SIZE)
                .thenCompose(this::expandCatalog)
                .thenApply(catalog -> new CatalogUpdateResponse(request.nodeUrl(), catalog));
    }

    private CompletableFuture<Catalog> expandCatalog(Catalog rootCatalog) {
        var partitions = rootCatalog.getDatasets().stream().collect(Collectors.groupingBy(Dataset::getClass));
        var subCatalogs = partitions.get(Catalog.class);

        if (subCatalogs == null || subCatalogs.isEmpty()) {
            return completedFuture(rootCatalog);
        }

        var expandedSubCatalogs = subCatalogs.stream()
                .map(ds -> (Catalog) ds)
                .map(subCatalog -> subCatalog.getDataServices().stream()
                        .map(DataService::getEndpointUrl)
                        .filter(Objects::nonNull)
                        .findFirst()
                        .map(url -> {
                            var id = ofNullable(subCatalog.getParticipantId()).orElseGet(rootCatalog::getParticipantId);
                            return new UpdateRequest(id, url);
                        })
                        .orElse(null))
                .filter(Objects::nonNull)
                .map(this)
                .map(CompletableFuture::join)
                .map(ur -> (CatalogUpdateResponse) ur)
                .map(CatalogUpdateResponse::getCatalog);

        var datasets = ofNullable(partitions.get(Dataset.class))
                .map(ArrayList::new)
                .orElseGet(ArrayList::new);
        expandedSubCatalogs.forEach(datasets::add);
        return completedFuture(copy(rootCatalog, datasets).build());
    }
}
