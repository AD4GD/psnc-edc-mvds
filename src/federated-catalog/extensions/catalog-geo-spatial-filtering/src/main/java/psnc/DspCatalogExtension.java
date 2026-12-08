package psnc;

import org.eclipse.edc.catalog.cache.sql.FederatedCatalogCacheStatements;
import org.eclipse.edc.connector.controlplane.services.spi.catalog.CatalogProtocolService;
import org.eclipse.edc.connector.controlplane.services.spi.protocol.ProtocolTokenValidator;
import org.eclipse.edc.participantcontext.spi.identity.ParticipantIdentityResolver;
import org.eclipse.edc.policy.engine.spi.PolicyEngine;
import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.runtime.metamodel.annotation.Provider;
import org.eclipse.edc.runtime.metamodel.annotation.Setting;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.eclipse.edc.spi.types.TypeManager;
import org.eclipse.edc.sql.QueryExecutor;
import org.eclipse.edc.transaction.datasource.spi.DataSourceRegistry;
import org.eclipse.edc.transaction.spi.TransactionContext;
import org.eclipse.edc.web.spi.WebService;
import org.eclipse.edc.web.spi.configuration.ApiContext;

/**
 * Serves the cached data space on the catalog's own DSP catalog endpoint, filtered per requester, see
 * {@link FederatedCatalogProtocolService}.
 */
@Extension(DspCatalogExtension.NAME)
public class DspCatalogExtension implements ServiceExtension {

    public static final String NAME = "Federated Catalog over DSP";

    @Setting(key = "edc.sql.store.federatedcatalog.datasource",
            description = "Datasource of the federated catalog cache",
            defaultValue = DataSourceRegistry.DEFAULT_DATASOURCE)
    private String dataSourceName;
    @Setting(key = "edc.participant.id", description = "The catalog's DID, published at /.well-known/federated-catalog")
    private String participantId;
    @Setting(key = "edc.dsp.callback.address", description = "The catalog's public DSP address, published at /.well-known/federated-catalog")
    private String dspCallbackAddress;

    // EDC's own service: injecting the type this extension also provides makes the control plane boot first, and the
    // provider below then replaces it for the DSP endpoint (EDC logs that as a warning)
    @Inject
    private CatalogProtocolService catalogProtocolService;
    @Inject
    private ProtocolTokenValidator tokenValidator;
    @Inject
    private ParticipantIdentityResolver identityResolver;
    @Inject
    private FederatedCatalogCacheStatements statements;
    @Inject
    private PolicyEngine policyEngine;
    @Inject
    private TypeManager typeManager;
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

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public void initialize(ServiceExtensionContext context) {
        webService.registerResource(ApiContext.PROTOCOL, new FederatedCatalogInfoController(participantId, dspCallbackAddress));
    }

    @Provider
    public CatalogProtocolService federatedCatalogProtocolService() {
        var evaluator = new AccessPolicyEvaluator(policyEngine, typeManager.getMapper(), dataSourceRegistry, dataSourceName,
                transactionContext, queryExecutor, monitor);
        var counter = new CatalogCounter(statements, dataSourceRegistry, dataSourceName, transactionContext, queryExecutor, typeManager.getMapper());
        return new FederatedCatalogProtocolService(tokenValidator, evaluator, counter, identityResolver);
    }
}
