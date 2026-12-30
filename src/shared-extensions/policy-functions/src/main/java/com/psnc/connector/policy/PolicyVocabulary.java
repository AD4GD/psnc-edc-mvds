package com.psnc.connector.policy;

import java.util.List;

/**
 * The ODRL policy vocabulary understood by this extension.
 * <p>
 * Every constraint is published under the canonical {@link #PSNC_POLICY_NAMESPACE}. The leftOperand IRIs that
 * were historically used by this dataspace (EDC namespace, bare demo keys) remain registered as aliases so that
 * policy definitions already stored by participants keep evaluating identically.
 */
public final class PolicyVocabulary {

    /** Expanded IRI of the ODRL {@code use} action, which all constraints of this extension apply to. */
    public static final String ODRL_USE_ACTION = "http://www.w3.org/ns/odrl/2/use";

    /** Legacy namespace under which this dataspace historically published its leftOperands. */
    public static final String EDC_NAMESPACE = "https://w3id.org/edc/v0.0.1/ns/";

    /** Canonical namespace for new policy definitions. */
    public static final String PSNC_POLICY_NAMESPACE = "https://w3id.org/psnc/policy/v1/";

    // Supported leftOperand IRIs. Each list contains aliases resolved by the same constraint function.
    public static final List<String> TIME_INTERVAL_KEYS = List.of(
            PSNC_POLICY_NAMESPACE + "timeInterval", EDC_NAMESPACE + "timeInterval");
    // No credential carries purpose or location. They stay bound, because EDC drops an unbound constraint.
    public static final List<String> PURPOSE_KEYS = List.of(
            PSNC_POLICY_NAMESPACE + "purpose", EDC_NAMESPACE + "purpose");
    public static final List<String> LOCATION_KEYS = List.of(
            PSNC_POLICY_NAMESPACE + "location", EDC_NAMESPACE + "regionLocation");
    public static final List<String> MEMBERSHIP_KEYS = List.of(
            PSNC_POLICY_NAMESPACE + "membership", "MembershipCredential", EDC_NAMESPACE + "MembershipCredential");
    public static final List<String> PARTICIPANT_KEYS = List.of(
            PSNC_POLICY_NAMESPACE + "participant");
    public static final List<String> CREDENTIAL_KEYS = List.of(
            PSNC_POLICY_NAMESPACE + "credential", "iSHARE.credential", EDC_NAMESPACE + "iSHARE.credential");
    public static final List<String> ROLE_KEYS = List.of(
            PSNC_POLICY_NAMESPACE + "role");
    public static final List<String> LEGAL_ADHERENCE_KEYS = List.of(
            PSNC_POLICY_NAMESPACE + "legalAdherence");
    /** A claim of a credential: this prefix, the credential type, "/" and the claim's path with dots (see {@code ClaimReference}). */
    public static final String CLAIM_PREFIX = PSNC_POLICY_NAMESPACE + "claim/";

    // The constraints of the Trust Framework (PTF 12.2, access authorization module) beside membership, participant and
    // timeInterval. The first four compare a claim of the MembershipCredential.
    public static final String COUNTRY_KEY = PSNC_POLICY_NAMESPACE + "country";
    public static final String MEMBER_OF_KEY = PSNC_POLICY_NAMESPACE + "memberOf";
    public static final String ASSURANCE_LEVEL_KEY = PSNC_POLICY_NAMESPACE + "assuranceLevel";
    public static final String DATA_SPACE_KEY = PSNC_POLICY_NAMESPACE + "dataSpace";
    public static final String ATTRIBUTE_KEY = PSNC_POLICY_NAMESPACE + "attribute";
    public static final String CATALOGUE_KEY = PSNC_POLICY_NAMESPACE + "catalogue";
    public static final String AUTHORIZATION_KEY = PSNC_POLICY_NAMESPACE + "authorization";
    public static final List<String> FRAMEWORK_KEYS = List.of(
            COUNTRY_KEY, MEMBER_OF_KEY, ASSURANCE_LEVEL_KEY, DATA_SPACE_KEY, ATTRIBUTE_KEY, CATALOGUE_KEY, AUTHORIZATION_KEY);

    // Demo-era duty from dcp-impl, kept bound: EDC drops an unbound constraint instead of failing it.
    public static final List<String> DATA_ACCESS_LEVEL_KEYS = List.of(
            "DataAccess.level", EDC_NAMESPACE + "DataAccess.level");

    // The standard usage terms (PTF 12.3): contract terms that no connector evaluates or refuses.
    public static final String ODRL_PURPOSE = "http://www.w3.org/ns/odrl/2/purpose";
    public static final String ODRL_DISTRIBUTE_ACTION = "http://www.w3.org/ns/odrl/2/distribute";
    public static final String ODRL_DELETE_ACTION = "http://www.w3.org/ns/odrl/2/delete";
    /** When the consumer deletes the data. */
    public static final List<String> DELETION_KEYS = List.of(
            "http://www.w3.org/ns/odrl/2/dateTime", "http://www.w3.org/ns/odrl/2/elapsedTime");

    // Credential vocabulary: which credential carries the claims the constraints evaluate.
    public static final String MEMBERSHIP_ISHARE_CREDENTIAL_TYPE = "TrustedParticipantCredential";
    public static final String MEMBERSHIP_DSH_CREDENTIAL_TYPE = "MembershipCredential";
    // The hub issues it to the Federated Catalog only, with this type alone (see README).
    public static final String FEDERATED_CATALOG_CREDENTIAL_TYPE = "FederatedCatalogCredential";
    public static final String DELEGATION_CREDENTIAL_TYPE = "DelegationCredential";
    public static final String ACCESS_AUTHORIZATION_CREDENTIAL_TYPE = "AccessAuthorizationCredential";

    /** Dataset property, only in the Federated Catalog crawler's catalog: {offer id: access policy}. */
    public static final String ACCESS_POLICIES_PROPERTY = PSNC_POLICY_NAMESPACE + "accessPolicies";

    /** iSHARE vocabulary the role / legalAdherence concepts read (see the credential's JSON-LD context). */
    public static final String ISHARE_CREDENTIALS_NAMESPACE = "https://schemas.ishare.eu/vocab#";

    // Catalog access (invariant 9): a provider asks for these types only when the caller declares them in its
    // access token. Closed list; the Federated Catalog is the only participant that declares it.
    public static final List<String> CATALOG_ACCESS_CREDENTIAL_TYPES = List.of(FEDERATED_CATALOG_CREDENTIAL_TYPE);

    private PolicyVocabulary() {
    }
}
