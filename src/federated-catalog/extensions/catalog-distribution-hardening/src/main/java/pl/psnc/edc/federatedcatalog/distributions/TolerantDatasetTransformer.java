package pl.psnc.edc.federatedcatalog.distributions;

import jakarta.json.Json;
import jakarta.json.JsonArray;
import jakarta.json.JsonObject;
import jakarta.json.JsonValue;
import org.eclipse.edc.connector.controlplane.catalog.spi.Dataset;
import org.eclipse.edc.connector.controlplane.catalog.spi.Distribution;
import org.eclipse.edc.jsonld.spi.JsonLdKeywords;
import org.eclipse.edc.jsonld.spi.transformer.AbstractJsonLdTransformer;
import org.eclipse.edc.policy.model.Policy;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.transform.spi.TransformerContext;
import org.jetbrains.annotations.NotNull;
import org.jetbrains.annotations.Nullable;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.function.Supplier;

import static com.psnc.connector.policy.PolicyVocabulary.ACCESS_POLICIES_PROPERTY;
import static jakarta.json.JsonValue.ValueType.ARRAY;
import static jakarta.json.JsonValue.ValueType.OBJECT;
import static org.eclipse.edc.jsonld.spi.PropertyAndTypeNames.DCAT_ACCESS_SERVICE_ATTRIBUTE;
import static org.eclipse.edc.jsonld.spi.PropertyAndTypeNames.DCAT_DATASET_TYPE;
import static org.eclipse.edc.jsonld.spi.PropertyAndTypeNames.DCAT_DISTRIBUTION_ATTRIBUTE;
import static org.eclipse.edc.jsonld.spi.PropertyAndTypeNames.DCT_FORMAT_ATTRIBUTE;
import static org.eclipse.edc.jsonld.spi.PropertyAndTypeNames.ODRL_POLICY_ATTRIBUTE;

/**
 * Stock {@code JsonObject -> Dataset} that skips an invalid distribution (or an invalid dataset, as null) instead of
 * failing the provider's whole catalog, and keeps the descriptive fields the stock {@code Distribution} drops.
 */
class TolerantDatasetTransformer extends AbstractJsonLdTransformer<JsonObject, Dataset> {

    private static final Set<String> STOCK_KEYS = Set.of(DCAT_ACCESS_SERVICE_ATTRIBUTE, DCT_FORMAT_ATTRIBUTE);

    private final Monitor monitor;

    TolerantDatasetTransformer(Monitor monitor) {
        super(JsonObject.class, Dataset.class);
        this.monitor = monitor;
    }

    @Override
    public @Nullable Dataset transform(@NotNull JsonObject object, @NotNull TransformerContext context) {
        var attempt = attempt(context, () -> {
            var builder = Dataset.Builder.newInstance();
            builder.id(nodeId(object));
            builder.distributions(new ArrayList<>());
            visitProperties(object, (key, value) -> property(key, value, builder, context));
            return builderResult(builder::build, context);
        });
        if (attempt.failed()) {
            monitor.warning("Skipped dataset %s: %s".formatted(nodeId(object), attempt.problems()));
            return null;
        }
        return attempt.value();
    }

    private void property(String key, JsonValue value, Dataset.Builder<?, ?> builder, TransformerContext context) {
        switch (key) {
            case ODRL_POLICY_ATTRIBUTE -> policies(value, builder, context);
            case DCAT_DISTRIBUTION_ATTRIBUTE -> distributions(value, builder, context);
            case ACCESS_POLICIES_PROPERTY -> builder.property(key, accessPolicies(value, context));
            default -> builder.property(key, transformGenericProperty(value, context));
        }
    }

    // {offer id: policy}, the form the cache's access filter reads; an entry that does not parse hides its offer
    private Map<String, Policy> accessPolicies(JsonValue value, TransformerContext context) {
        var policies = new HashMap<String, Policy>();
        for (var entry : value instanceof JsonArray array ? array : Json.createArrayBuilder().add(value).build()) {
            if (entry instanceof JsonObject object) {
                var policy = attempt(context, () -> context.transform(object, Policy.class));
                if (policy.failed()) {
                    monitor.warning("Skipped access policy of offer %s: %s".formatted(nodeId(object), policy.problems()));
                } else {
                    policies.put(nodeId(object), policy.value());
                }
            }
        }
        return policies;
    }

    private void distributions(JsonValue value, Dataset.Builder<?, ?> builder, TransformerContext context) {
        var described = new ArrayList<Object>();
        var hasDescription = false;
        for (var entry : value instanceof JsonArray array ? array : Json.createArrayBuilder().add(value).build()) {
            var distribution = distribution(entry, context);
            if (distribution == null) {
                continue;
            }
            builder.distribution(distribution);
            described.add(context.transform(entry, Object.class));
            hasDescription |= entry.asJsonObject().keySet().stream()
                    .anyMatch(k -> !JsonLdKeywords.KEYWORDS.contains(k) && !STOCK_KEYS.contains(k));
        }
        if (hasDescription) {
            // the output transformer prefers this property to the Distribution list, so the entries come back whole
            builder.property(DCAT_DISTRIBUTION_ATTRIBUTE, described);
        }
    }

    private @Nullable Distribution distribution(JsonValue entry, TransformerContext context) {
        if (!(entry instanceof JsonObject object) || !object.containsKey(DCAT_ACCESS_SERVICE_ATTRIBUTE) || !object.containsKey(DCT_FORMAT_ATTRIBUTE)) {
            monitor.warning("Skipped distribution without accessService or format: " + entry);
            return null;
        }
        var attempt = attempt(context, () -> context.transform(object, Distribution.class));
        if (attempt.failed()) {
            monitor.warning("Skipped invalid distribution %s: %s".formatted(entry, attempt.problems()));
            return null;
        }
        return attempt.value();
    }

    /**
     * Runs the action and takes the problems it reported off the context, so they do not fail the whole catalog.
     * Relies on getProblems() being the live list (it is in the stock TransformerContextImpl).
     */
    private static <T> Attempt<T> attempt(TransformerContext context, Supplier<T> action) {
        var problems = context.getProblems();
        var before = problems.size();
        T value = null;
        try {
            value = action.get();
        } catch (RuntimeException e) {
            problems.add(e.toString());
        }
        var added = problems.subList(before, problems.size());
        var reported = List.copyOf(added);
        added.clear();
        return new Attempt<>(value, reported);
    }

    private record Attempt<T>(T value, List<String> problems) {
        boolean failed() {
            return value == null || !problems.isEmpty();
        }
    }

    private void policies(JsonValue value, Dataset.Builder<?, ?> builder, TransformerContext context) {
        if (value instanceof JsonObject object) {
            builder.offer(nodeId(object), context.transform(object, Policy.class));
        } else if (value instanceof JsonArray array) {
            array.forEach(entry -> policies(entry, builder, context));
        } else {
            context.problem().unexpectedType().type(DCAT_DATASET_TYPE).property(ODRL_POLICY_ATTRIBUTE)
                    .actual(value == null ? "null" : value.getValueType().toString())
                    .expected(OBJECT).expected(ARRAY).report();
        }
    }
}
