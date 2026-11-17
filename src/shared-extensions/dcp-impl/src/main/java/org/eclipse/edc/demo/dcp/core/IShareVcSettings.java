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

/**
 * Derives iSHARE VC policy support from the existing iSHARE core configuration.
 *
 * <p>iSHARE core is configured only in an iSHARE dataspace (SAGE). CEADS and the
 * default dataspace do not set these settings, so the iSHARE-specific policy
 * vocabulary stays off there without a dedicated feature flag.
 */
public final class IShareVcSettings {
    public static final String ISHARE_PR_URL = "ishare.pr.url";
    public static final String ISHARE_CLIENT_ID = "ishare.client.id";
    public static final String ISHARE_VAULT_KEY_SECRET = "ishare.vault.key.secret";
    public static final String ISHARE_VAULT_CERT_SECRET = "ishare.vault.cert.secret";

    private IShareVcSettings() {
    }

    public static boolean isEnabled(ServiceExtensionContext context) {
        return isSet(context, ISHARE_PR_URL)
                && isSet(context, ISHARE_CLIENT_ID)
                && isSet(context, ISHARE_VAULT_KEY_SECRET)
                && isSet(context, ISHARE_VAULT_CERT_SECRET);
    }

    private static boolean isSet(ServiceExtensionContext context, String key) {
        var value = context.getSetting(key, null);
        return value != null && !value.isBlank();
    }
}
