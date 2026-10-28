package pl.psnc.edc.extension.textsearch;

import jakarta.json.JsonObject;
import org.eclipse.edc.spi.query.Criterion;
import org.eclipse.edc.spi.query.QuerySpec;
import org.eclipse.edc.transform.spi.TypeTransformerRegistry;
import org.eclipse.edc.validator.spi.JsonObjectValidatorRegistry;
import org.eclipse.edc.web.spi.exception.InvalidRequestException;
import org.eclipse.edc.web.spi.exception.ValidationFailureException;

import java.util.Map;

/**
 * Answers {@code {"count": n}} for the body of a {@code .../request} query, read the way the stock query endpoints
 * read it.
 */
abstract class BaseCountApiController {

    private final ManagementCounter counter;
    private final TypeTransformerRegistry transformerRegistry;
    private final JsonObjectValidatorRegistry validator;

    BaseCountApiController(ManagementCounter counter, TypeTransformerRegistry transformerRegistry, JsonObjectValidatorRegistry validator) {
        this.counter = counter;
        this.transformerRegistry = transformerRegistry;
        this.validator = validator;
    }

    protected Map<String, Long> count(String entity, JsonObject querySpecJson, Criterion... scope) {
        var query = querySpecJson == null ? QuerySpec.Builder.newInstance() : toQuerySpec(querySpecJson).toBuilder();
        for (var criterion : scope) {
            query.filter(criterion);
        }
        try {
            return Map.of("count", counter.count(entity, query.build()));
        } catch (IllegalArgumentException e) {
            throw new InvalidRequestException(e.getMessage());
        }
    }

    private QuerySpec toQuerySpec(JsonObject querySpecJson) {
        validator.validate(QuerySpec.EDC_QUERY_SPEC_TYPE, querySpecJson).orElseThrow(ValidationFailureException::new);
        return transformerRegistry.transform(querySpecJson, QuerySpec.class).orElseThrow(InvalidRequestException::new);
    }
}
