package com.psnc.connector.policy;

import org.eclipse.edc.spi.system.ServiceExtensionContext;

import java.util.Arrays;
import java.util.Locale;

import static com.psnc.connector.policy.PolicyVocabulary.MEMBERSHIP_DSH_CREDENTIAL_TYPE;
import static com.psnc.connector.policy.PolicyVocabulary.MEMBERSHIP_ISHARE_CREDENTIAL_TYPE;

/**
 * Which credential carries each policy concept, per dataspace profile (contract, section 4.2). The profile is
 * configuration ({@value #SETTING}); a concept the profile cannot evaluate is rejected at policy save and fails
 * closed at evaluation.
 */
public enum CredentialProfile {

    DSH(MEMBERSHIP_DSH_CREDENTIAL_TYPE, true, false),
    // iSHARE does not issue DataspaceParticipantCredential yet (contract, question 1); TrustedParticipantCredential
    // carries the same membership. Switch the constant when the issuer provides it.
    ISHARE(MEMBERSHIP_ISHARE_CREDENTIAL_TYPE, false, true);

    public static final String SETTING = "psnc.policy.credential.profile";

    private final String membershipCredentialType;
    private final boolean purposeAndLocation;
    private final boolean roleAndLegalAdherence;

    CredentialProfile(String membershipCredentialType, boolean purposeAndLocation, boolean roleAndLegalAdherence) {
        this.membershipCredentialType = membershipCredentialType;
        this.purposeAndLocation = purposeAndLocation;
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

    public String membershipCredentialType() {
        return membershipCredentialType;
    }

    public boolean supportsPurposeAndLocation() {
        return purposeAndLocation;
    }

    public boolean supportsRoleAndLegalAdherence() {
        return roleAndLegalAdherence;
    }
}
