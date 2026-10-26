package pl.psnc.edc.extension.textsearch;

import org.eclipse.edc.junit.extensions.DependencyInjectionExtension;
import org.eclipse.edc.query.CriterionOperatorRegistryImpl;
import org.eclipse.edc.spi.query.Criterion;
import org.eclipse.edc.spi.query.CriterionOperatorRegistry;
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;

import static org.assertj.core.api.Assertions.assertThat;

@ExtendWith(DependencyInjectionExtension.class)
class ManagementTextSearchExtensionTest {

    private final CriterionOperatorRegistry registry = CriterionOperatorRegistryImpl.ofDefaults();

    @BeforeEach
    void setUp(ServiceExtensionContext context) {
        context.registerService(CriterionOperatorRegistry.class, registry);
    }

    @Test
    void initialize_registersTextContainsForInMemoryStores(ManagementTextSearchExtension extension, ServiceExtensionContext context) {
        extension.initialize(context);

        var matches = registry.<Item>toPredicate(new Criterion("id", "text:contains", " BALTIC "));
        assertThat(matches.test(new Item("geo-baltic-sea"))).isTrue();
        assertThat(matches.test(new Item("geo-arctic"))).isFalse();
    }

    @Test
    void providesTheSearchingStatementsOfAllThreeStores(ManagementTextSearchExtension extension) {
        assertThat(extension.assetStatements()).isInstanceOf(TextSearchAssetStatements.class);
        assertThat(extension.policyDefinitionStatements()).isInstanceOf(TextSearchPolicyStatements.class);
        assertThat(extension.contractDefinitionStatements()).isInstanceOf(TextSearchContractDefinitionStatements.class);
    }

    private record Item(String id) {
    }
}
