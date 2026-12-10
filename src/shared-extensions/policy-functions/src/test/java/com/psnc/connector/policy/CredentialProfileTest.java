package com.psnc.connector.policy;

import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class CredentialProfileTest {

    private final ServiceExtensionContext context = mock();

    @Test
    void parsesBothProfilesIgnoringCaseAndWhitespace() {
        assertThat(profile("ishare")).isEqualTo(CredentialProfile.ISHARE);
        assertThat(profile(" ISHARE ")).isEqualTo(CredentialProfile.ISHARE);
        assertThat(profile("dsh")).isEqualTo(CredentialProfile.DSH);
    }

    @Test
    void defaultsToDsh() {
        when(context.getSetting(eq(CredentialProfile.SETTING), anyString())).thenReturn("dsh");

        assertThat(CredentialProfile.from(context)).isEqualTo(CredentialProfile.DSH);
    }

    @Test
    void rejectsUnknownProfiles() {
        assertThatThrownBy(() -> profile("catalog"))
                .isInstanceOf(IllegalArgumentException.class)
                .hasMessageContaining(CredentialProfile.SETTING);
    }

    @Test
    void mapsTheMembershipCredentialPerProfile() {
        assertThat(CredentialProfile.ISHARE.membershipCredentialType()).isEqualTo("TrustedParticipantCredential");
        assertThat(CredentialProfile.DSH.membershipCredentialType()).isEqualTo("MembershipCredential");
        assertThat(CredentialProfile.ISHARE.supportsPurposeAndLocation()).isTrue();
        assertThat(CredentialProfile.ISHARE.supportsDataAccessLevel()).isFalse();
        assertThat(CredentialProfile.DSH.supportsPurposeAndLocation()).isTrue();
        assertThat(CredentialProfile.DSH.supportsDataAccessLevel()).isTrue();
        assertThat(CredentialProfile.DSH.supportsRoleAndLegalAdherence()).isFalse();
        assertThat(CredentialProfile.ISHARE.supportsRoleAndLegalAdherence()).isTrue();
    }

    @Test
    void dataspaceSettingsApplyToTheIshareProfileOnlyAndEmptyMeansUnset() {
        when(context.getSetting(eq(CredentialProfile.DATASPACE_ID_SETTING), anyString())).thenReturn(" https://dataspace.test/ds ", "  ");

        assertThat(CredentialProfile.ISHARE.dataspaceSetting(context, CredentialProfile.DATASPACE_ID_SETTING)).isEqualTo("https://dataspace.test/ds");
        assertThat(CredentialProfile.ISHARE.dataspaceSetting(context, CredentialProfile.DATASPACE_ID_SETTING)).isNull();
        assertThat(CredentialProfile.DSH.dataspaceSetting(context, CredentialProfile.DATASPACE_ID_SETTING)).isNull();
    }

    private CredentialProfile profile(String value) {
        when(context.getSetting(eq(CredentialProfile.SETTING), anyString())).thenReturn(value);
        return CredentialProfile.from(context);
    }
}
