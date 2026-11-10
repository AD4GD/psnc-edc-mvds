package pl.psnc.edc.extension.textsearch;

import org.eclipse.edc.junit.extensions.DependencyInjectionExtension;
import org.eclipse.edc.query.CriterionOperatorRegistryImpl;
import org.eclipse.edc.spi.query.Criterion;
import org.eclipse.edc.spi.query.CriterionOperatorRegistry;
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.eclipse.edc.web.spi.WebService;
import org.eclipse.edc.web.spi.configuration.ApiContext;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.isA;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;

@ExtendWith(DependencyInjectionExtension.class)
class ManagementTextSearchExtensionTest {

    private final CriterionOperatorRegistry registry = CriterionOperatorRegistryImpl.ofDefaults();
    private final WebService webService = mock(WebService.class);

    @BeforeEach
    void setUp(ServiceExtensionContext context) {
        context.registerService(CriterionOperatorRegistry.class, registry);
        context.registerService(WebService.class, webService);
    }

    @Test
    void initialize_registersTextContainsForInMemoryStores(ManagementTextSearchExtension extension, ServiceExtensionContext context) {
        extension.initialize(context);

        var matches = registry.<Item>toPredicate(new Criterion("id", "text:contains", " BALTIC "));
        assertThat(matches.test(new Item("geo-baltic-sea"))).isTrue();
        assertThat(matches.test(new Item("geo-arctic"))).isFalse();
    }

    @Test
    void initialize_servesTheTotalsOfTheV3AndV5betaQueries(ManagementTextSearchExtension extension, ServiceExtensionContext context) {
        extension.initialize(context);

        // one resource per entity and API version
        verify(webService, times(5)).registerResource(eq(ApiContext.MANAGEMENT), isA(CountApiV3Controller.class));
        verify(webService, times(5)).registerResource(eq(ApiContext.MANAGEMENT), isA(CountApiV5Controller.class));
    }

    @Test
    void providesTheSearchingStatementsOfAllFiveStores(ManagementTextSearchExtension extension) {
        assertThat(extension.assetStatements()).isInstanceOf(TextSearchAssetStatements.class);
        assertThat(extension.policyDefinitionStatements()).isInstanceOf(TextSearchPolicyStatements.class);
        assertThat(extension.contractDefinitionStatements()).isInstanceOf(TextSearchContractDefinitionStatements.class);
        assertThat(extension.contractNegotiationStatements()).isInstanceOf(TextSearchContractNegotiationStatements.class);
        assertThat(extension.transferProcessStatements()).isInstanceOf(TextSearchTransferProcessStatements.class);
    }

    private record Item(String id) {
    }
}
