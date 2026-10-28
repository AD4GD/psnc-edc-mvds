package com.psnc.connector.policy;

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
import org.eclipse.edc.spi.query.CriterionOperatorRegistry;
import org.eclipse.edc.spi.system.ServiceExtension;

/**
 * Lets the Federated Catalog list every offer: its catalog requests skip the access policies, see
 * {@link FederatedCatalogDatasetResolver}. Contract negotiation evaluates them as before.
 */
@Extension(FederatedCatalogListingExtension.NAME)
public class FederatedCatalogListingExtension implements ServiceExtension {

    public static final String NAME = "PSNC Federated Catalog Listing";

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

    @Override
    public String name() {
        return NAME;
    }

    @Provider
    public DatasetResolver federatedCatalogDatasetResolver() {
        var crawlerResolver = new DatasetResolverImpl(
                new UnrestrictedContractDefinitionResolver(contractDefinitionStore, policyDefinitionStore),
                assetIndex, policyDefinitionStore, distributionResolver, criterionOperatorRegistry);
        return new FederatedCatalogDatasetResolver(datasetResolver, crawlerResolver, new FederatedCatalogCrawler(trustedIssuerRegistry));
    }
}
