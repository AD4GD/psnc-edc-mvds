package pl.psnc.edc.extension.textsearch;

import org.eclipse.edc.connector.controlplane.store.sql.assetindex.schema.AssetStatements;
import org.eclipse.edc.connector.controlplane.store.sql.contractdefinition.schema.ContractDefinitionStatements;
import org.eclipse.edc.connector.controlplane.store.sql.policydefinition.store.schema.SqlPolicyStoreStatements;
import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.runtime.metamodel.annotation.Provider;
import org.eclipse.edc.spi.query.CriterionOperatorRegistry;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;

import java.util.Locale;

/**
 * Adds the {@code text:contains} criterion to the management API queries of assets, policy definitions and contract
 * definitions, so a client can search and page them on the server. It provides the SQL statements of those three
 * stores, which inject them as optional and fall back to plain Postgres without this extension (see README).
 */
@Extension(ManagementTextSearchExtension.NAME)
public class ManagementTextSearchExtension implements ServiceExtension {

    public static final String NAME = "Management API Text Search";

    @Inject
    private CriterionOperatorRegistry criterionOperatorRegistry;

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
}
