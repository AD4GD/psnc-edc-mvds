package pl.psnc.edc.dataspace.sql;

import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.runtime.metamodel.annotation.Provider;
import org.eclipse.edc.runtime.metamodel.annotation.Setting;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.eclipse.edc.spi.types.TypeManager;
import org.eclipse.edc.sql.QueryExecutor;
import org.eclipse.edc.sql.bootstrapper.SqlSchemaBootstrapper;
import org.eclipse.edc.transaction.datasource.spi.DataSourceRegistry;
import org.eclipse.edc.transaction.spi.TransactionContext;
import pl.psnc.edc.dataspace.DataspaceDescriptionStore;
import pl.psnc.edc.dataspace.VerifiedCredentialStore;

@Extension("PSNC Data Space Description SQL Store")
public class SqlDataspaceDescriptionStoreExtension implements ServiceExtension {

    @Setting(key = "edc.sql.store.dataspacedescription.datasource", defaultValue = DataSourceRegistry.DEFAULT_DATASOURCE,
            description = "Datasource of the data space description and the verified credentials")
    private String dataSourceName;

    @Inject
    private DataSourceRegistry dataSourceRegistry;
    @Inject
    private TransactionContext transactionContext;
    @Inject
    private QueryExecutor queryExecutor;
    @Inject
    private SqlSchemaBootstrapper schemaBootstrapper;
    @Inject
    private TypeManager typeManager;

    @Override
    public void initialize(ServiceExtensionContext context) {
        schemaBootstrapper.addStatementFromResource(dataSourceName, "dataspace-description-schema.sql", getClass().getClassLoader());
    }

    @Provider
    public DataspaceDescriptionStore sqlDataspaceDescriptionStore() {
        return new SqlDataspaceDescriptionStore(dataSourceRegistry, dataSourceName, transactionContext, queryExecutor);
    }

    @Provider
    public VerifiedCredentialStore sqlVerifiedCredentialStore() {
        return new SqlVerifiedCredentialStore(dataSourceRegistry, dataSourceName, transactionContext, queryExecutor, typeManager.getMapper());
    }
}
