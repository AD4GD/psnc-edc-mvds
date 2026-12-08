package psnc;

import org.eclipse.edc.catalog.cache.sql.FederatedCatalogCacheStatements;
import org.eclipse.edc.jsonld.spi.JsonLd;
import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.runtime.metamodel.annotation.Provider;
import org.eclipse.edc.runtime.metamodel.annotation.Setting;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.query.CriterionOperatorRegistry;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.eclipse.edc.spi.types.TypeManager;
import org.eclipse.edc.sql.QueryExecutor;
import org.eclipse.edc.sql.bootstrapper.SqlSchemaBootstrapper;
import org.eclipse.edc.transaction.datasource.spi.DataSourceRegistry;
import org.eclipse.edc.transaction.spi.TransactionContext;
import org.eclipse.edc.transform.spi.TypeTransformerRegistry;
import org.eclipse.edc.web.jersey.providers.jsonld.JerseyJsonLdInterceptor;
import org.eclipse.edc.web.spi.WebService;
import org.eclipse.edc.web.spi.configuration.ApiContext;

import java.sql.SQLException;
import java.util.HashMap;
import java.util.Map;

import static java.lang.String.format;
import static org.eclipse.edc.spi.constants.CoreConstants.JSON_LD;

/**
 * Provides the {@link FederatedCatalogCacheStatements} of the SQL federated catalog cache with
 * {@link PostGisDialectStatements}, which adds the geo:, json: and text: dataset filters and page:datasets paging
 * to the catalog query API. The stock cache injects the statements as optional and uses plain Postgres when nobody
 * provides them. Also serves the query's total ({@link CatalogCountApiController}).
 * <p>
 * The geo: filters need PostGIS in the catalog database (see README).
 */
@Extension(value = GeoSpatialFilteringExtension.NAME)
public class GeoSpatialFilteringExtension implements ServiceExtension {

    public static final String NAME = "Federated Catalog Geo-Spatial & Metadata Filtering";

    public static final String NAMESPACES_SETTING = "edc.catalog.query.namespaces";

    @Setting(key = NAMESPACES_SETTING,
            description = "Comma-separated prefix=IRI pairs merged over the built-in JSON-LD namespaces" +
                    " used to expand metadata paths, e.g. 'ex=http://example.org/'",
            required = false)
    private String namespaceOverrides;

    @Setting(key = "edc.catalog.query.geo.default.path",
            description = "Metadata path of the dataset location used when a geo: criterion has a blank left operand",
            defaultValue = "dct:spatial")
    private String defaultGeometryPath;

    @Setting(key = "edc.sql.store.federatedcatalog.datasource",
            description = "Datasource of the federated catalog cache, where the filter functions are created",
            defaultValue = DataSourceRegistry.DEFAULT_DATASOURCE)
    private String dataSourceName;

    @Inject
    private CriterionOperatorRegistry criterionOperatorRegistry;
    @Inject
    private SqlSchemaBootstrapper sqlSchemaBootstrapper;
    @Inject
    private DataSourceRegistry dataSourceRegistry;
    @Inject
    private TransactionContext transactionContext;
    @Inject
    private QueryExecutor queryExecutor;
    @Inject
    private Monitor monitor;
    @Inject
    private WebService webService;
    @Inject
    private JsonLd jsonLd;
    @Inject
    private TypeManager typeManager;
    @Inject
    private TypeTransformerRegistry transformerRegistry;

    private PostGisDialectStatements statements;

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public void initialize(ServiceExtensionContext context) {
        sqlSchemaBootstrapper.addStatementFromResource(dataSourceName, "catalog-cache-jsonb.sql");
        sqlSchemaBootstrapper.addStatementFromResource(dataSourceName, "geo-filtering-functions.sql");
        // the query API rejects criteria whose operator is not registered; only the SQL cache evaluates these
        PostGisDialectStatements.OPERATORS.forEach(operator -> criterionOperatorRegistry.registerOperator(operator, String.class,
                (property, operandRight) -> {
                    throw new IllegalArgumentException(format("Operator '%s' is only supported by the SQL catalog cache", operator));
                }));

        var counter = new CatalogCounter(statements(), dataSourceRegistry, dataSourceName, transactionContext, queryExecutor, typeManager.getMapper());
        webService.registerResource(ApiContext.MANAGEMENT, new CatalogCountApiController(counter, transformerRegistry.forContext("management-api")));
        // the same JSON-LD expansion as the v4 catalog query, whose body the count takes
        webService.registerDynamicResource(ApiContext.MANAGEMENT, CatalogCountApiController.class,
                new JerseyJsonLdInterceptor(jsonLd, typeManager, JSON_LD, "MANAGEMENT_API:v4"));
    }

    @Override
    public void start() {
        if (!isPostGisInstalled()) {
            monitor.warning(format("%s: PostGIS is not installed in datasource '%s', geo: catalog filters will fail" +
                    " (json:, text: and page: criteria work)", NAME, dataSourceName));
        }
    }

    @Provider
    public FederatedCatalogCacheStatements postGisDialectStatements() {
        return statements();
    }

    // one instance for the catalog cache and the count endpoint
    private PostGisDialectStatements statements() {
        if (statements == null) {
            var pathResolver = new JsonLdPathResolver(parseNamespaces(namespaceOverrides));
            monitor.info(format("%s: geo:, json:, text: and page: catalog criteria enabled (default geometry path: %s)",
                    NAME, defaultGeometryPath));
            statements = new PostGisDialectStatements(monitor, pathResolver, defaultGeometryPath);
        }
        return statements;
    }

    private boolean isPostGisInstalled() {
        return transactionContext.execute(() -> {
            try (var connection = dataSourceRegistry.resolve(dataSourceName).getConnection()) {
                return queryExecutor.single(connection, false, resultSet -> true,
                        "SELECT 1 FROM pg_extension WHERE extname = 'postgis'") != null;
            } catch (SQLException e) {
                monitor.warning(format("%s: could not check for PostGIS: %s", NAME, e.getMessage()));
                return true;
            }
        });
    }

    private Map<String, String> parseNamespaces(String configValue) {
        var namespaces = new HashMap<String, String>();
        if (configValue == null || configValue.isBlank()) {
            return namespaces;
        }
        for (var entry : configValue.split(",")) {
            var parts = entry.trim().split("=", 2);
            if (parts.length != 2 || parts[0].isBlank() || parts[1].isBlank()) {
                throw new IllegalArgumentException(format(
                        "Invalid entry '%s' in setting '%s': expected 'prefix=IRI'", entry, NAMESPACES_SETTING));
            }
            namespaces.put(parts[0].trim(), parts[1].trim());
        }
        return namespaces;
    }
}
