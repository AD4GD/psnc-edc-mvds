/*
 *  Copyright (c) 2024 Metaform Systems, Inc.
 *
 *  This program and the accompanying materials are made available under the
 *  terms of the Apache License, Version 2.0 which is available at
 *  https://www.apache.org/licenses/LICENSE-2.0
 *
 *  SPDX-License-Identifier: Apache-2.0
 *
 *  Contributors:
 *       Metaform Systems, Inc. - initial API and implementation
 *       PSNC - converted to bootstrap endpoint for production use
 *
 */

package org.eclipse.edc.identityhub.seed;

import org.eclipse.edc.identityhub.spi.participantcontext.IdentityHubParticipantContextService;
import org.eclipse.edc.participantcontext.spi.config.service.ParticipantContextConfigService;
import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.runtime.metamodel.annotation.Setting;
import org.eclipse.edc.spi.security.Vault;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.eclipse.edc.web.spi.WebService;

/**
 * Exposes a bootstrap endpoint for creating the Identity Hub super-user.
 * <p>
 * Unlike the original demo extension that auto-created the super-user on startup
 * (which failed when Vault was sealed), this extension registers an HTTP endpoint
 * that can be called externally when all infrastructure is confirmed ready.
 * <p>
 * The endpoint is self-protecting: it only works when no participants exist yet.
 */
@Extension(value = ParticipantContextSeedExtension.NAME)
public class ParticipantContextSeedExtension implements ServiceExtension {
    public static final String NAME = "ParticipantContext Bootstrap Extension";
    public static final String DEFAULT_SUPER_USER_PARTICIPANT_ID = "super-user";

    @Setting(key = "edc.ih.api.superuser.key", description = "Explicitly set the initial API key for the Super-User")
    public static final String SUPERUSER_APIKEY_PROPERTY = "edc.ih.api.superuser.key";

    @Setting(key = "edc.ih.api.superuser.id", description = "Config value to set the super-user's participant ID.", defaultValue = DEFAULT_SUPER_USER_PARTICIPANT_ID)
    public static final String SUPERUSER_PARTICIPANT_ID_PROPERTY = "edc.ih.api.superuser.id";

    @Setting(key = "edc.vault.hashicorp.url", description = "Hashicorp Vault URL used to build per-participant vault config")
    public static final String VAULT_URL_PROPERTY = "edc.vault.hashicorp.url";

    @Setting(key = "edc.vault.hashicorp.token", description = "Hashicorp Vault token used to build per-participant vault config")
    public static final String VAULT_TOKEN_PROPERTY = "edc.vault.hashicorp.token";

    @Setting(key = "edc.vault.hashicorp.api.secret.path", description = "Vault secret path used to build per-participant vault config", defaultValue = "/v1/secret")
    public static final String VAULT_SECRET_PATH_PROPERTY = "edc.vault.hashicorp.api.secret.path";
    public static final String VAULT_SECRET_PATH_DEFAULT = "/v1/secret";

    // The bootstrap endpoint is unauthenticated, so the destructive path stays off
    // unless an operator turns it on for a maintenance window.
    @Setting(key = "edc.ih.api.superuser.overwrite.enabled", description = "Allow POST /api/bootstrap?force=true to delete and recreate an existing super-user.", defaultValue = "false")
    public static final String SUPERUSER_OVERWRITE_ENABLED_PROPERTY = "edc.ih.api.superuser.overwrite.enabled";

    @Inject
    private IdentityHubParticipantContextService participantContextService;

    @Inject
    private ParticipantContextConfigService participantContextConfigService;

    @Inject
    private Vault vault;

    @Inject
    private WebService webService;

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public void initialize(ServiceExtensionContext context) {
        var monitor = context.getMonitor();
        var superUserParticipantId = context.getSetting(SUPERUSER_PARTICIPANT_ID_PROPERTY, DEFAULT_SUPER_USER_PARTICIPANT_ID);
        var superUserApiKey = context.getSetting(SUPERUSER_APIKEY_PROPERTY, null);
        var vaultUrl = context.getSetting(VAULT_URL_PROPERTY, null);
        var vaultToken = context.getSetting(VAULT_TOKEN_PROPERTY, null);
        var vaultSecretPath = context.getSetting(VAULT_SECRET_PATH_PROPERTY, VAULT_SECRET_PATH_DEFAULT);
        var overwriteEnabled = context.getSetting(SUPERUSER_OVERWRITE_ENABLED_PROPERTY, false);

        var controller = new BootstrapController(participantContextService, participantContextConfigService,
                vault, monitor, superUserParticipantId, superUserApiKey, vaultUrl, vaultToken, vaultSecretPath,
                overwriteEnabled);
        webService.registerResource(controller);

        monitor.info("Bootstrap endpoint registered at POST /api/bootstrap");
        if (overwriteEnabled) {
            monitor.warning("Super-user overwrite is ENABLED: POST /api/bootstrap?force=true will delete and recreate the super-user.");
        }
    }
}
