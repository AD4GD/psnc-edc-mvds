package com.psnc.connector.policy;

import org.eclipse.edc.spi.system.ServiceExtensionContext;

import java.util.Arrays;
import java.util.Locale;
import java.util.function.Supplier;

import static com.psnc.connector.policy.PolicyVocabulary.MEMBERSHIP_DSH_CREDENTIAL_TYPE;
import static com.psnc.connector.policy.PolicyVocabulary.MEMBERSHIP_ISHARE_CREDENTIAL_TYPE;

/**
 * Which credential carries each policy concept, per dataspace profile (contract, section 4.2). The profile is
 * configuration ({@value #SETTING}); a concept the profile cannot evaluate is rejected at policy save and fails
 * closed at evaluation.
 */
public enum CredentialProfile {

    DSH(MEMBERSHIP_DSH_CREDENTIAL_TYPE, false),
    // iSHARE does not issue DataspaceParticipantCredential yet (contract, question 1); TrustedParticipantCredential
    // carries the same membership. Switch the constant when the issuer provides it.
    ISHARE(MEMBERSHIP_ISHARE_CREDENTIAL_TYPE, true);

    public static final String SETTING = "psnc.policy.credential.profile";

    private final String membershipCredentialType;
    private final boolean roleAndLegalAdherence;

    CredentialProfile(String membershipCredentialType, boolean roleAndLegalAdherence) {
        this.membershipCredentialType = membershipCredentialType;
        this.roleAndLegalAdherence = roleAndLegalAdherence;
    }

    public static CredentialProfile from(ServiceExtensionContext context) {
        var value = context.getSetting(SETTING, DSH.name());
        return Arrays.stream(values())
                .filter(profile -> profile.name().equals(value.trim().toUpperCase(Locale.ROOT)))
                .findFirst()
                .orElseThrow(() -> new IllegalArgumentException(
                        "%s must be one of %s, was '%s'".formatted(SETTING, Arrays.toString(values()), value)));
    }

    /** The data space's name for something in iSHARE credentials; always null on a profile without such credentials. */
    public Supplier<String> inDataspace(Supplier<String> name) {
        return this == ISHARE ? name : () -> null;
    }

    public String membershipCredentialType() {
        return membershipCredentialType;
    }

    /** The credentials of the Trust Framework (PTF 10.1), which iSHARE does not issue. */
    public boolean supportsFrameworkCredentials() {
        return this == DSH;
    }

    public boolean supportsRoleAndLegalAdherence() {
        return roleAndLegalAdherence;
    }
}
