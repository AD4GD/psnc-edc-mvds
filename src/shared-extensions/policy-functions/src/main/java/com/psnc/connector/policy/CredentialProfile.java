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

    DSH(MEMBERSHIP_DSH_CREDENTIAL_TYPE, true, true, false),
    // iSHARE does not issue DataspaceParticipantCredential yet (contract, question 1); TrustedParticipantCredential
    // carries the same membership. Switch the constant when the issuer provides it.
    // purpose and location come from the hub's DataProcessorCredential, which iSHARE has no claim for (decision D21).
    ISHARE(MEMBERSHIP_ISHARE_CREDENTIAL_TYPE, true, false, true);

    public static final String SETTING = "psnc.policy.credential.profile";

    private final String membershipCredentialType;
    private final boolean purposeAndLocation;
    private final boolean dataAccessLevel;
    private final boolean roleAndLegalAdherence;

    CredentialProfile(String membershipCredentialType, boolean purposeAndLocation, boolean dataAccessLevel, boolean roleAndLegalAdherence) {
        this.membershipCredentialType = membershipCredentialType;
        this.purposeAndLocation = purposeAndLocation;
        this.dataAccessLevel = dataAccessLevel;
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

    public boolean supportsPurposeAndLocation() {
        return purposeAndLocation;
    }

    public boolean supportsDataAccessLevel() {
        return dataAccessLevel;
    }

    public boolean supportsRoleAndLegalAdherence() {
        return roleAndLegalAdherence;
    }
}
