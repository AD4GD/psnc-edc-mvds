package com.psnc.connector.policy;

import com.psnc.connector.policy.catalog.AccessPolicyExport;
import com.psnc.connector.policy.catalog.FederatedCatalogCrawler;
import com.psnc.connector.policy.catalog.FederatedCatalogDatasetResolver;
import com.psnc.connector.policy.catalog.UnrestrictedContractDefinitionResolver;
import org.eclipse.edc.connector.controlplane.asset.spi.index.AssetIndex;
import org.eclipse.edc.connector.controlplane.catalog.DatasetResolverImpl;
import org.eclipse.edc.connector.controlplane.catalog.spi.DatasetResolver;
import org.eclipse.edc.connector.controlplane.catalog.spi.DistributionResolver;
import org.eclipse.edc.connector.controlplane.contract.spi.offer.store.ContractDefinitionStore;
import org.eclipse.edc.connector.controlplane.policy.spi.store.PolicyDefinitionStore;
import org.eclipse.edc.iam.verifiablecredentials.spi.validation.TrustedIssuerRegistry;
import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.runtime.metamodel.annotation.Provider;
import org.eclipse.edc.policy.model.Policy;
import org.eclipse.edc.spi.EdcException;
import org.eclipse.edc.spi.query.CriterionOperatorRegistry;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.eclipse.edc.transform.spi.TypeTransformerRegistry;
import jakarta.json.JsonObject;

/**
 * Lets the Federated Catalog list every offer: its catalog requests skip the access policies, see
 * {@link FederatedCatalogDatasetResolver}. Contract negotiation evaluates them as before.
 */
@Extension(FederatedCatalogListingExtension.NAME)
public class FederatedCatalogListingExtension implements ServiceExtension {

    public static final String NAME = "PSNC Federated Catalog Listing";

    static final String DSP_TRANSFORMER_CONTEXT = "dsp-api:2025-1";

    // EDC's resolver: injecting the type this extension also provides makes Catalog Core boot first, and the
    // provider below then replaces its resolver for every other extension (EDC logs that as a warning)
    @Inject
    private DatasetResolver datasetResolver;
    @Inject
    private ContractDefinitionStore contractDefinitionStore;
    @Inject
    private PolicyDefinitionStore policyDefinitionStore;
    @Inject
    private AssetIndex assetIndex;
    @Inject
    private DistributionResolver distributionResolver;
    @Inject
    private CriterionOperatorRegistry criterionOperatorRegistry;
    @Inject
    private TrustedIssuerRegistry trustedIssuerRegistry;
    @Inject
    private TypeTransformerRegistry transformerRegistry;

    private String dataspaceId;
    private String catalogRole;

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public void initialize(ServiceExtensionContext context) {
        var profile = CredentialProfile.from(context);
        dataspaceId = profile.dataspaceSetting(context, CredentialProfile.DATASPACE_ID_SETTING);
        catalogRole = profile.dataspaceSetting(context, CredentialProfile.CATALOG_ROLE_SETTING);
    }

    @Provider
    public DatasetResolver federatedCatalogDatasetResolver() {
        var crawlerResolver = new DatasetResolverImpl(
                new UnrestrictedContractDefinitionResolver(contractDefinitionStore, policyDefinitionStore),
                assetIndex, policyDefinitionStore, distributionResolver, criterionOperatorRegistry);
        var export = new AccessPolicyExport(contractDefinitionStore, policyDefinitionStore, this::toJsonLd);
        return new FederatedCatalogDatasetResolver(datasetResolver, crawlerResolver, new FederatedCatalogCrawler(trustedIssuerRegistry, dataspaceId, catalogRole), export);
    }

    // the DSP transformer, so the access policies have the shape of the offers next to them
    private JsonObject toJsonLd(Policy policy) {
        return transformerRegistry.forContext(DSP_TRANSFORMER_CONTEXT).transform(policy, JsonObject.class).orElseThrow(failure ->
                new EdcException("Access policy not serializable: " + failure.getFailureDetail()));
    }
}
