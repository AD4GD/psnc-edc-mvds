package pl.psnc.edc.extension.textsearch;

import org.eclipse.edc.api.auth.spi.AuthorizationService;
import org.eclipse.edc.connector.controlplane.store.sql.assetindex.schema.AssetStatements;
import org.eclipse.edc.connector.controlplane.store.sql.contractdefinition.schema.ContractDefinitionStatements;
import org.eclipse.edc.connector.controlplane.store.sql.contractnegotiation.store.schema.ContractNegotiationStatements;
import org.eclipse.edc.connector.controlplane.store.sql.transferprocess.store.schema.TransferProcessStoreStatements;
import org.eclipse.edc.connector.controlplane.store.sql.policydefinition.store.schema.SqlPolicyStoreStatements;
import org.eclipse.edc.jsonld.spi.JsonLd;
import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.runtime.metamodel.annotation.Provider;
import org.eclipse.edc.runtime.metamodel.annotation.Setting;
import org.eclipse.edc.spi.query.CriterionOperatorRegistry;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.eclipse.edc.spi.types.TypeManager;
import org.eclipse.edc.sql.QueryExecutor;
import org.eclipse.edc.sql.lease.spi.LeaseStatements;
import org.eclipse.edc.transaction.datasource.spi.DataSourceRegistry;
import org.eclipse.edc.transaction.spi.TransactionContext;
import org.eclipse.edc.transform.spi.TypeTransformerRegistry;
import org.eclipse.edc.validator.spi.JsonObjectValidatorRegistry;
import org.eclipse.edc.web.jersey.providers.jsonld.JerseyJsonLdInterceptor;
import org.eclipse.edc.web.spi.WebService;
import org.eclipse.edc.web.spi.configuration.ApiContext;

import java.time.Clock;
import java.util.Locale;
import java.util.Map;

import static org.eclipse.edc.spi.constants.CoreConstants.JSON_LD;
import static pl.psnc.edc.extension.textsearch.ManagementCounter.ASSETS;
import static pl.psnc.edc.extension.textsearch.ManagementCounter.CONTRACT_AGREEMENTS;
import static pl.psnc.edc.extension.textsearch.ManagementCounter.TRANSFER_PROCESSES;
import static pl.psnc.edc.extension.textsearch.ManagementCounter.CONTRACT_DEFINITIONS;
import static pl.psnc.edc.extension.textsearch.ManagementCounter.POLICY_DEFINITIONS;

/**
 * Adds the {@code text:contains} criterion to the management API queries of assets, policy definitions, contract
 * definitions and contract agreements, so a client can search and page them on the server. It provides the SQL
 * statements of those stores, which inject them as optional and fall back to plain Postgres without this extension,
 * and serves the queries' totals (see README).
 */
@Extension(ManagementTextSearchExtension.NAME)
public class ManagementTextSearchExtension implements ServiceExtension {

    public static final String NAME = "Management API Text Search";

    // the stores' own datasource settings, so the totals are counted where the entries are
    @Setting(key = "edc.sql.store.asset.datasource", description = "Datasource of the asset store",
            defaultValue = DataSourceRegistry.DEFAULT_DATASOURCE)
    private String assetDataSource;
    @Setting(key = "edc.sql.store.policy.datasource", description = "Datasource of the policy definition store",
            defaultValue = DataSourceRegistry.DEFAULT_DATASOURCE)
    private String policyDataSource;
    @Setting(key = "edc.sql.store.contractdefinition.datasource", description = "Datasource of the contract definition store",
            defaultValue = DataSourceRegistry.DEFAULT_DATASOURCE)
    private String contractDefinitionDataSource;
    @Setting(key = "edc.sql.store.contractnegotiation.datasource", description = "Datasource of the contract negotiation store",
            defaultValue = DataSourceRegistry.DEFAULT_DATASOURCE)
    private String contractNegotiationDataSource;

    @Setting(key = "edc.sql.store.transferprocess.datasource", description = "Datasource of the transfer process store",
            defaultValue = DataSourceRegistry.DEFAULT_DATASOURCE)
    private String transferProcessDataSource;

    @Inject
    private CriterionOperatorRegistry criterionOperatorRegistry;
    @Inject
    private WebService webService;
    @Inject
    private JsonLd jsonLd;
    @Inject
    private TypeManager typeManager;
    @Inject
    private TypeTransformerRegistry transformerRegistry;
    @Inject
    private JsonObjectValidatorRegistry validator;
    @Inject
    private AuthorizationService authorizationService;
    @Inject
    private DataSourceRegistry dataSourceRegistry;
    @Inject
    private TransactionContext transactionContext;
    @Inject
    private QueryExecutor queryExecutor;
    @Inject
    private LeaseStatements leaseStatements;
    @Inject
    private Clock clock;

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public void initialize(ServiceExtensionContext context) {
        // the query API rejects unregistered operators; this predicate only serves in-memory stores, where the
        // search is limited to the left operand's own value
        criterionOperatorRegistry.registerOperator(TextSearch.OPERATOR, String.class, (property, text) ->
                String.valueOf(property).toLowerCase(Locale.ROOT).contains(String.valueOf(text).trim().toLowerCase(Locale.ROOT)));

        var counter = new ManagementCounter(Map.of(
                ASSETS, new ManagementCounter.Store(assetStatements()::createQuery, assetDataSource),
                POLICY_DEFINITIONS, new ManagementCounter.Store(policyDefinitionStatements()::createQuery, policyDataSource),
                CONTRACT_DEFINITIONS, new ManagementCounter.Store(contractDefinitionStatements()::createQuery, contractDefinitionDataSource),
                CONTRACT_AGREEMENTS, new ManagementCounter.Store(contractNegotiationStatements()::createAgreementsQuery, contractNegotiationDataSource),
                TRANSFER_PROCESSES, new ManagementCounter.Store(transferProcessStatements()::createQuery, transferProcessDataSource)),
                dataSourceRegistry, transactionContext, queryExecutor);
        var requests = new CountRequests(counter, transformerRegistry.forContext("management-api"), validator);
        // the same JSON-LD scopes as the stock v3 and v5beta query endpoints, whose bodies the counts take
        CountApiV3Controller.resources(requests).forEach(resource -> registerCountResource(resource, "MANAGEMENT_API"));
        CountApiV5Controller.resources(requests, authorizationService).forEach(resource -> registerCountResource(resource, "MANAGEMENT_API:v4"));
    }

    private void registerCountResource(Object resource, String jsonLdScope) {
        webService.registerResource(ApiContext.MANAGEMENT, resource);
        webService.registerDynamicResource(ApiContext.MANAGEMENT, resource.getClass(),
                new JerseyJsonLdInterceptor(jsonLd, typeManager, JSON_LD, jsonLdScope));
    }

    @Provider
    public AssetStatements assetStatements() {
        return new TextSearchAssetStatements();
    }

    @Provider
    public SqlPolicyStoreStatements policyDefinitionStatements() {
        return new TextSearchPolicyStatements();
    }

    @Provider
    public ContractDefinitionStatements contractDefinitionStatements() {
        return new TextSearchContractDefinitionStatements();
    }

    @Provider
    public ContractNegotiationStatements contractNegotiationStatements() {
        return new TextSearchContractNegotiationStatements(leaseStatements, clock);
    }

    @Provider
    public TransferProcessStoreStatements transferProcessStatements() {
        return new TextSearchTransferProcessStatements(leaseStatements, clock);
    }
}
