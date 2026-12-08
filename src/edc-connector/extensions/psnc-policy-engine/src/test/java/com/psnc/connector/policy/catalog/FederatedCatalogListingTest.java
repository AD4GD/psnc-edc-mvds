package com.psnc.connector.policy.catalog;

import com.psnc.connector.policy.FederatedCatalogListingExtension;
import com.psnc.connector.policy.PsncPolicyFunctionsExtension;
import org.eclipse.edc.boot.system.injection.ObjectFactory;
import org.eclipse.edc.connector.controlplane.asset.spi.domain.Asset;
import org.eclipse.edc.connector.controlplane.asset.spi.index.AssetIndex;
import org.eclipse.edc.connector.controlplane.catalog.ContractDefinitionResolverImpl;
import org.eclipse.edc.connector.controlplane.catalog.DatasetResolverImpl;
import org.eclipse.edc.connector.controlplane.catalog.spi.Dataset;
import org.eclipse.edc.connector.controlplane.catalog.spi.DatasetResolver;
import org.eclipse.edc.connector.controlplane.catalog.spi.DistributionResolver;
import org.eclipse.edc.connector.controlplane.catalog.spi.policy.CatalogPolicyContext;
import org.eclipse.edc.connector.controlplane.contract.policy.PolicyEquality;
import org.eclipse.edc.connector.controlplane.contract.spi.ContractOfferId;
import org.eclipse.edc.connector.controlplane.contract.spi.offer.store.ContractDefinitionStore;
import org.eclipse.edc.connector.controlplane.contract.spi.policy.ContractNegotiationPolicyContext;
import org.eclipse.edc.connector.controlplane.contract.spi.types.offer.ContractDefinition;
import org.eclipse.edc.connector.controlplane.contract.spi.validation.ValidatableConsumerOffer;
import org.eclipse.edc.connector.controlplane.contract.validation.ContractValidationServiceImpl;
import org.eclipse.edc.connector.controlplane.policy.spi.PolicyDefinition;
import org.eclipse.edc.connector.controlplane.policy.spi.store.PolicyDefinitionStore;
import org.eclipse.edc.iam.verifiablecredentials.spi.validation.TrustedIssuerRegistry;
import org.eclipse.edc.junit.extensions.DependencyInjectionExtension;
import org.eclipse.edc.participant.spi.ParticipantAgent;
import org.eclipse.edc.participantcontext.spi.types.ParticipantContext;
import org.eclipse.edc.policy.engine.PolicyEngineImpl;
import org.eclipse.edc.policy.engine.RuleBindingRegistryImpl;
import org.eclipse.edc.policy.engine.ScopeFilter;
import org.eclipse.edc.policy.engine.spi.PolicyEngine;
import org.eclipse.edc.policy.engine.spi.RuleBindingRegistry;
import org.eclipse.edc.policy.engine.validation.RuleValidator;
import org.eclipse.edc.policy.model.Action;
import org.eclipse.edc.policy.model.AtomicConstraint;
import org.eclipse.edc.policy.model.LiteralExpression;
import org.eclipse.edc.policy.model.Operator;
import org.eclipse.edc.policy.model.Permission;
import org.eclipse.edc.policy.model.Policy;
import org.eclipse.edc.policy.model.Prohibition;
import jakarta.json.Json;
import jakarta.json.JsonArray;
import jakarta.json.JsonObject;
import org.eclipse.edc.spi.query.CriterionOperatorRegistry;
import org.eclipse.edc.spi.result.Result;
import org.eclipse.edc.transform.spi.TypeTransformerRegistry;
import org.eclipse.edc.spi.query.QuerySpec;
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.eclipse.edc.spi.types.domain.DataAddress;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;

import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.stream.Stream;

import static com.psnc.connector.policy.PolicyVocabulary.ACCESS_POLICIES_PROPERTY;
import static com.psnc.connector.policy.PolicyVocabulary.FEDERATED_CATALOG_CREDENTIAL_TYPE;
import static com.psnc.connector.policy.PolicyVocabulary.MEMBERSHIP_CREDENTIAL_TYPE;
import static com.psnc.connector.policy.PolicyVocabulary.ODRL_USE_ACTION;
import static com.psnc.connector.policy.PolicyVocabulary.PSNC_POLICY_NAMESPACE;
import static com.psnc.connector.policy.catalog.TestAgents.HUB;
import static com.psnc.connector.policy.catalog.TestAgents.agent;
import static com.psnc.connector.policy.catalog.TestAgents.trustedIssuers;
import static org.assertj.core.api.Assertions.assertThat;
import static org.eclipse.edc.connector.controlplane.catalog.spi.policy.CatalogPolicyContext.CATALOG_SCOPE;
import static org.eclipse.edc.connector.controlplane.contract.spi.policy.ContractNegotiationPolicyContext.NEGOTIATION_SCOPE;
import static org.eclipse.edc.iam.verifiablecredentials.spi.validation.TrustedIssuerRegistry.WILDCARD;
import static org.eclipse.edc.policy.model.Operator.IS_ANY_OF;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyList;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

/**
 * The listing bypass with the real policy engine, this module's constraints, and EDC's own resolver and negotiation
 * validation.
 */
@ExtendWith(DependencyInjectionExtension.class)
class FederatedCatalogListingTest {

    private static final String PROTOCOL = "dataspace-protocol-http:2025-1";
    private static final String ASSET_ID = "asset-1";
    private static final String LISTED = "did:web:listed";
    private static final String OUTSIDER = "did:web:outsider";
    private static final String MEMBERSHIP_ISSUER = "did:web:membership-issuer";

    private static final ParticipantAgent CATALOG_AGENT =
            agent("did:web:catalog", HUB, MEMBERSHIP_CREDENTIAL_TYPE, FEDERATED_CATALOG_CREDENTIAL_TYPE);
    private static final ParticipantAgent LISTED_AGENT = agent(LISTED, HUB, MEMBERSHIP_CREDENTIAL_TYPE);
    private static final ParticipantAgent OUTSIDER_AGENT = agent(OUTSIDER, HUB, MEMBERSHIP_CREDENTIAL_TYPE);

    private final RuleBindingRegistry ruleBindingRegistry = new RuleBindingRegistryImpl();
    private final PolicyEngine policyEngine = new PolicyEngineImpl(new ScopeFilter(ruleBindingRegistry), new RuleValidator(ruleBindingRegistry));
    private final ContractDefinitionStore contractDefinitionStore = mock();
    private final PolicyDefinitionStore policyDefinitionStore = mock();
    private final AssetIndex assetIndex = mock();
    private final ParticipantContext provider = ParticipantContext.Builder.newInstance()
            .participantContextId("provider").identity("did:web:provider").build();
    private final ContractDefinition definition = ContractDefinition.Builder.newInstance()
            .id("definition-1").accessPolicyId("access").contractPolicyId("contract").build();

    private DatasetResolver datasetResolver;

    @BeforeEach
    void setUp(ServiceExtensionContext context, ObjectFactory factory) {
        policyEngine.registerScope(CATALOG_SCOPE, CatalogPolicyContext.class);
        policyEngine.registerScope(NEGOTIATION_SCOPE, ContractNegotiationPolicyContext.class);
        context.registerService(PolicyEngine.class, policyEngine);
        context.registerService(RuleBindingRegistry.class, ruleBindingRegistry);
        factory.constructInstance(PsncPolicyFunctionsExtension.class).initialize(context);

        var asset = Asset.Builder.newInstance().id(ASSET_ID)
                .dataAddress(DataAddress.Builder.newInstance().type("HttpData").build()).build();
        when(assetIndex.queryAssets(any())).thenAnswer(invocation -> Stream.of(asset));
        when(assetIndex.findById(ASSET_ID)).thenReturn(asset);
        when(assetIndex.countAssets(anyList())).thenReturn(1L);
        when(contractDefinitionStore.findAll(any())).thenAnswer(invocation -> Stream.of(definition));
        store("contract", Policy.Builder.newInstance().permission(use()).build());

        var distributionResolver = mock(DistributionResolver.class);
        var criterionOperatorRegistry = mock(CriterionOperatorRegistry.class);
        context.registerService(DatasetResolver.class, new DatasetResolverImpl(
                new ContractDefinitionResolverImpl(contractDefinitionStore, policyEngine, policyDefinitionStore),
                assetIndex, policyDefinitionStore, distributionResolver, criterionOperatorRegistry));
        context.registerService(ContractDefinitionStore.class, contractDefinitionStore);
        context.registerService(PolicyDefinitionStore.class, policyDefinitionStore);
        context.registerService(AssetIndex.class, assetIndex);
        context.registerService(DistributionResolver.class, distributionResolver);
        context.registerService(CriterionOperatorRegistry.class, criterionOperatorRegistry);
        when(contractDefinitionStore.findById(definition.getId())).thenReturn(definition);
        var transformerRegistry = mock(TypeTransformerRegistry.class);
        when(transformerRegistry.forContext(any())).thenReturn(transformerRegistry);
        when(transformerRegistry.transform(any(Policy.class), eq(JsonObject.class))).thenAnswer(invocation ->
                Result.success(Json.createObjectBuilder().add("policy", invocation.getArgument(0, Policy.class).getPermissions().size()).build()));
        context.registerService(TypeTransformerRegistry.class, transformerRegistry);
        context.registerService(TrustedIssuerRegistry.class, trustedIssuers(Map.of(
                HUB, Set.of(WILDCARD), MEMBERSHIP_ISSUER, Set.of(MEMBERSHIP_CREDENTIAL_TYPE))));
        datasetResolver = factory.constructInstance(FederatedCatalogListingExtension.class).federatedCatalogDatasetResolver();
    }

    @Test
    void anOfferForListedParticipants_isListedToThemAndTheCatalog() {
        store("access", Policy.Builder.newInstance().permission(use(participant(IS_ANY_OF, LISTED))).build());

        assertThat(listedTo(CATALOG_AGENT)).containsExactly(ASSET_ID);
        assertThat(listedTo(LISTED_AGENT)).containsExactly(ASSET_ID);
        assertThat(listedTo(OUTSIDER_AGENT)).isEmpty();
    }

    @Test
    void aCatalogCredentialFromAnIssuerTrustedForMembershipOnly_getsTheAccessPolicyEvaluated() {
        store("access", Policy.Builder.newInstance().permission(use(participant(IS_ANY_OF, LISTED))).build());

        var impostor = agent("did:web:impostor", MEMBERSHIP_ISSUER, MEMBERSHIP_CREDENTIAL_TYPE, FEDERATED_CATALOG_CREDENTIAL_TYPE);
        assertThat(listedTo(impostor)).isEmpty();
    }

    @Test
    void aProhibitionInTheAccessPolicy_stillAppliesToEveryoneButTheCatalog() {
        store("access", Policy.Builder.newInstance().permission(use())
                .prohibition(Prohibition.Builder.newInstance().action(useAction()).constraint(participant(IS_ANY_OF, OUTSIDER)).build())
                .build());

        assertThat(listedTo(OUTSIDER_AGENT)).isEmpty();
        assertThat(listedTo(LISTED_AGENT)).containsExactly(ASSET_ID);
        assertThat(listedTo(CATALOG_AGENT)).containsExactly(ASSET_ID);
    }

    @Test
    void theCatalog_getsEachOffersAccessPolicyAndNobodyElseDoes() {
        store("access", Policy.Builder.newInstance().permission(use(participant(IS_ANY_OF, LISTED))).build());

        var crawled = datasetsFor(CATALOG_AGENT).get(0);
        var offerId = crawled.getOffers().keySet().iterator().next();
        assertThat(crawled.getProperty(ACCESS_POLICIES_PROPERTY)).isInstanceOfSatisfying(JsonArray.class, policies -> {
            assertThat(policies).hasSize(1);
            assertThat(policies.getJsonObject(0).getString("@id")).isEqualTo(offerId);
            assertThat(policies.getJsonObject(0).getInt("policy")).isEqualTo(1);
        });
        assertThat(datasetsFor(LISTED_AGENT).get(0).getProperties()).doesNotContainKey(ACCESS_POLICIES_PROPERTY);
    }

    @Test
    void anOfferWithoutItsAccessPolicy_staysHiddenFromTheCatalog() {
        assertThat(listedTo(CATALOG_AGENT)).isEmpty();
    }

    @Test
    void aDatasetRequestFromTheCatalog_isNotBypassed() {
        store("access", Policy.Builder.newInstance().permission(use(participant(IS_ANY_OF, LISTED))).build());

        assertThat(datasetResolver.getById(provider, CATALOG_AGENT, ASSET_ID, PROTOCOL)).isNull();
        assertThat(datasetResolver.getById(provider, LISTED_AGENT, ASSET_ID, PROTOCOL)).isNotNull();
    }

    @Test
    void negotiation_stillEvaluatesTheAccessPolicyForTheCatalog() {
        var accessPolicy = Policy.Builder.newInstance().permission(use(participant(IS_ANY_OF, LISTED))).build();
        store("access", accessPolicy);
        var validation = new ContractValidationServiceImpl(assetIndex, policyEngine, mock(PolicyEquality.class));
        var offer = ValidatableConsumerOffer.Builder.newInstance()
                .offerId(ContractOfferId.create(definition.getId(), ASSET_ID))
                .contractDefinition(definition)
                .accessPolicy(accessPolicy)
                .contractPolicy(policyDefinitionStore.findById("contract").getPolicy())
                .build();

        assertThat(validation.validateInitialOffer(CATALOG_AGENT, offer).failed()).isTrue();
        assertThat(validation.validateInitialOffer(LISTED_AGENT, offer).succeeded()).isTrue();
    }

    private List<String> listedTo(ParticipantAgent agent) {
        return datasetsFor(agent).stream().map(Dataset::getId).toList();
    }

    private List<Dataset> datasetsFor(ParticipantAgent agent) {
        try (var datasets = datasetResolver.query(provider, agent, QuerySpec.none(), PROTOCOL)) {
            return datasets.toList();
        }
    }

    private void store(String id, Policy policy) {
        when(policyDefinitionStore.findById(id)).thenReturn(PolicyDefinition.Builder.newInstance().id(id).policy(policy).build());
    }

    private static Permission use(AtomicConstraint... constraints) {
        var permission = Permission.Builder.newInstance().action(useAction());
        for (var constraint : constraints) {
            permission.constraint(constraint);
        }
        return permission.build();
    }

    private static Action useAction() {
        return Action.Builder.newInstance().type(ODRL_USE_ACTION).build();
    }

    private static AtomicConstraint participant(Operator operator, String dids) {
        return AtomicConstraint.Builder.newInstance()
                .leftExpression(new LiteralExpression(PSNC_POLICY_NAMESPACE + "participant"))
                .operator(operator)
                .rightExpression(new LiteralExpression(dids))
                .build();
    }
}
