package pl.psnc.edc.extension.fccriteria;

import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.spi.query.CriterionOperatorRegistry;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;

import java.util.List;

/**
 * Lets a catalog request to the Federated Catalog carry its query operators: the management API rejects a criterion
 * whose operator is not registered here. Only the Federated Catalog evaluates them.
 */
@Extension(FederatedCatalogCriteriaExtension.NAME)
public class FederatedCatalogCriteriaExtension implements ServiceExtension {

    public static final String NAME = "Federated Catalog Criteria";

    // the operators of the catalog's catalog-geo-spatial-filtering extension (PostGisDialectStatements.OPERATORS)
    static final List<String> OPERATORS = List.of(
            "geo:intersects", "geo:within", "geo:covers", "geo:coverspoint", "json:eq", "json:like", "text:contains", "page:datasets", "page:catalogs");

    @Inject
    private CriterionOperatorRegistry criterionOperatorRegistry;

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public void initialize(ServiceExtensionContext context) {
        OPERATORS.forEach(operator -> criterionOperatorRegistry.registerOperator(operator, String.class, (property, operandRight) -> {
            throw new IllegalArgumentException("Operator '%s' is evaluated by the Federated Catalog only".formatted(operator));
        }));
    }
}
