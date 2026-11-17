/*
 *  Copyright (c) 2026 PSNC
 *
 *  This program and the accompanying materials are made available under the
 *  terms of the Apache License, Version 2.0 which is available at
 *  https://www.apache.org/licenses/LICENSE-2.0
 *
 *  SPDX-License-Identifier: Apache-2.0
 */

package org.eclipse.edc.demo.dcp.core;

import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class IShareVcSettingsTest {
    private final ServiceExtensionContext context = mock(ServiceExtensionContext.class);

    @Test
    void enabledWhenIShareCoreIsConfigured() {
        configure("https://pr.example.org", "EU.EORI.TEST", "ishare-private-key", "ishare-certificate-chain");

        assertThat(IShareVcSettings.isEnabled(context)).isTrue();
    }

    @Test
    void disabledWhenAnyRequiredSettingIsMissing() {
        configure("https://pr.example.org", "EU.EORI.TEST", "ishare-private-key", null);

        assertThat(IShareVcSettings.isEnabled(context)).isFalse();
    }

    @Test
    void disabledWhenSettingsAreBlank() {
        configure(" ", "", "ishare-private-key", "ishare-certificate-chain");

        assertThat(IShareVcSettings.isEnabled(context)).isFalse();
    }

    private void configure(String prUrl, String clientId, String vaultKey, String vaultCert) {
        when(context.getSetting(IShareVcSettings.ISHARE_PR_URL, null)).thenReturn(prUrl);
        when(context.getSetting(IShareVcSettings.ISHARE_CLIENT_ID, null)).thenReturn(clientId);
        when(context.getSetting(IShareVcSettings.ISHARE_VAULT_KEY_SECRET, null)).thenReturn(vaultKey);
        when(context.getSetting(IShareVcSettings.ISHARE_VAULT_CERT_SECRET, null)).thenReturn(vaultCert);
    }
}
