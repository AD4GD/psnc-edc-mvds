package pl.psnc.edc.federatedcatalog.distributions;

import jakarta.json.Json;
import jakarta.json.JsonObject;
import org.eclipse.edc.catalog.transform.JsonObjectToDistributionTransformer;
import org.eclipse.edc.connector.controlplane.catalog.spi.Catalog;
import org.eclipse.edc.connector.controlplane.catalog.spi.Dataset;
import org.eclipse.edc.json.JacksonTypeManager;
import org.assertj.core.api.InstanceOfAssertFactories;
import org.eclipse.edc.policy.model.Action;
import org.eclipse.edc.policy.model.AtomicConstraint;
import org.eclipse.edc.policy.model.LiteralExpression;
import org.eclipse.edc.policy.model.Operator;
import org.eclipse.edc.policy.model.Permission;
import org.eclipse.edc.policy.model.Policy;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.transform.TypeTransformerRegistryImpl;
import org.eclipse.edc.transform.spi.TransformerContext;
import org.eclipse.edc.transform.transformer.edc.to.JsonValueToGenericTypeTransformer;
import org.eclipse.edc.transform.spi.TypeTransformer;
import org.jetbrains.annotations.NotNull;
import org.junit.jupiter.api.Test;

import java.util.List;

import static com.psnc.connector.policy.PolicyVocabulary.ACCESS_POLICIES_PROPERTY;
import static org.eclipse.edc.spi.constants.CoreConstants.JSON_LD;
import static org.assertj.core.api.Assertions.assertThat;
import static org.eclipse.edc.jsonld.spi.PropertyAndTypeNames.DCAT_ACCESS_SERVICE_ATTRIBUTE;
import static org.eclipse.edc.jsonld.spi.PropertyAndTypeNames.DCAT_DISTRIBUTION_ATTRIBUTE;
import static org.eclipse.edc.jsonld.spi.PropertyAndTypeNames.DCT_FORMAT_ATTRIBUTE;
import static org.eclipse.edc.jsonld.spi.PropertyAndTypeNames.ODRL_POLICY_ATTRIBUTE;

class TolerantDatasetTransformerTest {

    private static final String TITLE = "http://purl.org/dc/terms/title";
    private static final String DATASET = "http://www.w3.org/ns/dcat#dataset";

    private final TypeTransformerRegistryImpl registry = new TypeTransformerRegistryImpl();

    TolerantDatasetTransformerTest() {
        registry.register(new JsonValueToGenericTypeTransformer(new JacksonTypeManager(), JSON_LD));
        registry.register(new JsonObjectToDistributionTransformer());
        registry.register(new TypeTransformer<JsonObject, Policy>() {
            @Override
            public Class<JsonObject> getInputType() {
                return JsonObject.class;
            }

            @Override
            public Class<Policy> getOutputType() {
                return Policy.class;
            }

            @Override
            public Policy transform(@NotNull JsonObject input, @NotNull TransformerContext context) {
                return Policy.Builder.newInstance().build();
            }
        });
        registry.register(new TolerantDatasetTransformer(new Monitor() { }));
        registry.register(new DatasetSkippingCatalogTransformer());
    }

    @Test
    void stockEntries_giveTheStockDistributionsAndNoExtraProperty() {
        var dataset = transform(dataset("d1", stock("pull"), stock("push")));

        assertThat(dataset.getDistributions()).hasSize(2);
        assertThat(dataset.getProperties()).doesNotContainKey(DCAT_DISTRIBUTION_ATTRIBUTE);
    }

    @Test
    void entryWithoutAccessServiceOrFormat_isSkippedAndTheRestKept() {
        var noService = Json.createObjectBuilder().add(DCT_FORMAT_ATTRIBUTE, id("pull")).build();
        var noFormat = Json.createObjectBuilder().add(DCAT_ACCESS_SERVICE_ATTRIBUTE, id("svc")).build();

        var dataset = transform(dataset("d1", noService, noFormat, stock("push")));

        assertThat(dataset.getDistributions()).hasSize(1);
        assertThat(dataset.getDistributions().get(0).getFormat()).isEqualTo("push");
    }

    @Test
    void datasetWithoutAnyValidEntry_isKeptWithEmptyList() {
        var dataset = transform(dataset("d1", Json.createObjectBuilder().add(TITLE, "x").build()));

        assertThat(dataset).isNotNull();
        assertThat(dataset.getDistributions()).isEmpty();
    }

    @Test
    void entryTheStockTransformerRejects_isSkipped() {
        var rejected = Json.createObjectBuilder().add(DCT_FORMAT_ATTRIBUTE, id("pull"))
                .add(DCAT_ACCESS_SERVICE_ATTRIBUTE, Json.createValue(5)).build();

        assertThat(transform(dataset("d1", rejected, stock("push"))).getDistributions()).hasSize(1);
    }

    @Test
    void descriptiveFields_areKeptUnderDistributionProperty() {
        var described = Json.createObjectBuilder(stock("pull")).add(TITLE, "STAC items").build();

        var dataset = transform(dataset("d1", stock("push"), described));

        assertThat(dataset.getDistributions()).hasSize(2);
        assertThat(dataset.getProperties().get(DCAT_DISTRIBUTION_ATTRIBUTE)).asList().hasSize(2)
                .anyMatch(entry -> entry.toString().contains("STAC items"));
    }

    @Test
    void invalidDataset_isSkipped() {
        var broken = Json.createObjectBuilder().add("@id", "d1").add(ODRL_POLICY_ATTRIBUTE, "not a policy").build();

        assertThat(registry.transform(broken, Dataset.class).getContent()).isNull();
    }

    @Test
    void invalidDatasetInCatalog_doesNotFailTheCatalog() {
        var broken = Json.createObjectBuilder().add("@id", "bad").add(ODRL_POLICY_ATTRIBUTE, "not a policy").build();
        var catalog = Json.createObjectBuilder().add("@id", "c")
                .add(DATASET, Json.createArrayBuilder().add(broken).add(dataset("good", stock("pull"))))
                .build();

        var result = registry.transform(catalog, Catalog.class);

        assertThat(result.succeeded()).isTrue();
        assertThat(result.getContent().getDatasets()).extracting(Dataset::getId).containsExactly("good");
    }

    @Test
    void accessPolicies_areKeptAsPoliciesByOfferId() {
        var policies = Json.createArrayBuilder().add(id("offer-1")).add(id("offer-2"));
        var dataset = Json.createObjectBuilder(dataset("d1", stock("pull"))).add(ACCESS_POLICIES_PROPERTY, policies).build();

        assertThat(transform(dataset).getProperty(ACCESS_POLICIES_PROPERTY)).asInstanceOf(InstanceOfAssertFactories.MAP)
                .containsOnlyKeys("offer-1", "offer-2")
                .allSatisfy((offerId, policy) -> assertThat(policy).isInstanceOf(Policy.class));
    }

    // the cache stores policies in this (Jackson) form, and its public-policy SQL reads these field names
    @Test
    void cachedPolicyForm_hasTheFieldsThePublicPolicySqlReads() throws Exception {
        var constraint = AtomicConstraint.Builder.newInstance().leftExpression(new LiteralExpression("purpose"))
                .operator(Operator.EQ).rightExpression(new LiteralExpression("research")).build();
        var policy = Policy.Builder.newInstance()
                .permission(Permission.Builder.newInstance().action(Action.Builder.newInstance().type("use").build()).constraint(constraint).build())
                .build();

        var json = new JacksonTypeManager().getMapper().readTree(new JacksonTypeManager().getMapper().writeValueAsString(policy));

        assertThat(json.path("permissions").get(0).path("constraints").size()).isEqualTo(1);
        assertThat(json.path("permissions").get(0).has("duties")).isTrue();
        assertThat(json.has("prohibitions")).isTrue();
        assertThat(json.has("obligations")).isTrue();
    }

    private Dataset transform(JsonObject dataset) {
        return registry.transform(dataset, Dataset.class).getContent();
    }

    private JsonObject dataset(String id, JsonObject... distributions) {
        var entries = Json.createArrayBuilder();
        List.of(distributions).forEach(entries::add);
        return Json.createObjectBuilder().add("@id", id).add(DCAT_DISTRIBUTION_ATTRIBUTE, entries)
                .add(ODRL_POLICY_ATTRIBUTE, id("offer")).build();
    }

    private JsonObject stock(String format) {
        return Json.createObjectBuilder().add(DCT_FORMAT_ATTRIBUTE, id(format)).add(DCAT_ACCESS_SERVICE_ATTRIBUTE, id("svc")).build();
    }

    private JsonObject id(String value) {
        return Json.createObjectBuilder().add("@id", value).build();
    }
}
