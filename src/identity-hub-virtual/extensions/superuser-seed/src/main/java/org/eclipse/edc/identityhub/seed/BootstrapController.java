/*
 *  Copyright (c) 2025 PSNC
 *
 *  This program and the accompanying materials are made available under the
 *  terms of the Apache License, Version 2.0 which is available at
 *  https://www.apache.org/licenses/LICENSE-2.0
 *
 *  SPDX-License-Identifier: Apache-2.0
 *
 *  Contributors:
 *       PSNC - initial API and implementation
 *
 */

package org.eclipse.edc.identityhub.seed;

import jakarta.ws.rs.Consumes;
import jakarta.ws.rs.POST;
import jakarta.ws.rs.Path;
import jakarta.ws.rs.Produces;
import jakarta.ws.rs.core.MediaType;
import jakarta.ws.rs.core.Response;
import org.eclipse.edc.identityhub.spi.authentication.ServicePrincipal;
import org.eclipse.edc.identityhub.spi.participantcontext.IdentityHubParticipantContextService;
import org.eclipse.edc.identityhub.spi.participantcontext.model.KeyDescriptor;
import org.eclipse.edc.identityhub.spi.participantcontext.model.ParticipantManifest;
import org.eclipse.edc.participantcontext.spi.config.model.ParticipantContextConfiguration;
import org.eclipse.edc.participantcontext.spi.config.service.ParticipantContextConfigService;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.security.Vault;

import java.util.List;
import java.util.Map;

import static java.util.Optional.ofNullable;

/**
 * Bootstrap controller for creating the Identity Hub super-user.
 * <p>
 * This endpoint is designed to be called by an external init script after
 * all infrastructure (Vault, database) is confirmed ready. It is self-protecting:
 * if the super-user already exists, it returns 200 with a message instead of failing.
 * <p>
 * No authentication is required — the endpoint verifies Vault connectivity before
 * proceeding, and it is intended to be called once during initial deployment.
 */
@Path("/bootstrap")
@Consumes(MediaType.APPLICATION_JSON)
@Produces(MediaType.APPLICATION_JSON)
public class BootstrapController {

    private static final String VAULT_PROBE_KEY = "__vault_health_probe__";
    private static final String VAULT_CONFIG_KEY = "edc.vault.hashicorp.config";

    private final IdentityHubParticipantContextService participantContextService;
    private final ParticipantContextConfigService participantContextConfigService;
    private final Vault vault;
    private final Monitor monitor;
    private final String superUserParticipantId;
    private final String superUserApiKey;
    private final String vaultUrl;
    private final String vaultToken;
    private final String vaultSecretPath;

    public BootstrapController(IdentityHubParticipantContextService participantContextService,
                               ParticipantContextConfigService participantContextConfigService,
                               Vault vault,
                               Monitor monitor,
                               String superUserParticipantId,
                               String superUserApiKey,
                               String vaultUrl,
                               String vaultToken,
                               String vaultSecretPath) {
        this.participantContextService = participantContextService;
        this.participantContextConfigService = participantContextConfigService;
        this.vault = vault;
        this.monitor = monitor;
        this.superUserParticipantId = superUserParticipantId;
        this.superUserApiKey = superUserApiKey;
        this.vaultUrl = vaultUrl;
        this.vaultToken = vaultToken;
        this.vaultSecretPath = vaultSecretPath;
    }

    /**
     * Creates the super-user participant context.
     * <p>
     * Returns:
     * - 200 with API key if super-user was created successfully
     * - 200 with message if super-user already exists (idempotent)
     * - 503 if Vault is not reachable
     * - 500 if creation fails for any other reason
     */
    @POST
    public Response bootstrap() {
        monitor.info("Bootstrap endpoint called — checking super-user status...");

        // Check if super-user already exists
        if (participantContextService.getParticipantContext(superUserParticipantId).succeeded()) {
            monitor.info("Super-user '%s' already exists — ensuring ParticipantContextConfiguration is present.".formatted(superUserParticipantId));
            ensureParticipantContextConfig();
            return Response.ok(Map.of(
                    "status", "already_exists",
                    "participantId", superUserParticipantId,
                    "message", "Super-user already exists. Use the configured API key."
            )).build();
        }

        // Verify Vault is reachable before creating the super-user
        var vaultCheck = vault.storeSecret(VAULT_PROBE_KEY, "probe");
        if (vaultCheck.failed()) {
            monitor.warning("Bootstrap: Vault is not reachable — %s".formatted(vaultCheck.getFailureDetail()));
            return Response.status(Response.Status.SERVICE_UNAVAILABLE)
                    .entity(Map.of(
                            "status", "error",
                            "message", "Vault is not reachable. Ensure Vault is initialized and unsealed before calling bootstrap.",
                            "detail", vaultCheck.getFailureDetail()
                    )).build();
        }
        vault.deleteSecret(VAULT_PROBE_KEY);

        // Create the super-user
        monitor.info("Creating super-user '%s'...".formatted(superUserParticipantId));

        var result = participantContextService.createParticipantContext(ParticipantManifest.Builder.newInstance()
                .participantContextId(superUserParticipantId)
                .did("did:web:%s".formatted(superUserParticipantId))
                .active(true)
                .key(KeyDescriptor.Builder.newInstance()
                        .keyGeneratorParams(Map.of("algorithm", "EdDSA", "curve", "Ed25519"))
                        .keyId("%s-key".formatted(superUserParticipantId))
                        .privateKeyAlias("%s-alias".formatted(superUserParticipantId))
                        .build())
                .roles(List.of(ServicePrincipal.ROLE_ADMIN))
                .build());

        if (result.failed()) {
            monitor.severe("Bootstrap: Failed to create super-user — %s".formatted(result.getFailureDetail()));
            return Response.serverError()
                    .entity(Map.of(
                            "status", "error",
                            "message", "Failed to create super-user.",
                            "detail", result.getFailureDetail()
                    )).build();
        }

        // Create ParticipantContextConfiguration with Vault settings so that
        // the multi-tenant HashicorpVault can resolve secrets for this participant.
        ensureParticipantContextConfig();

        // Determine the API key (override from config or auto-generated)
        var generatedKey = result.getContent();
        var apiKey = ofNullable(superUserApiKey).orElse(generatedKey.apiKey());

        // If an override key is configured, store it in Vault
        if (superUserApiKey != null) {
            participantContextService.getParticipantContext(superUserParticipantId)
                    .onSuccess(pc -> {
                        var storeResult = vault.storeSecret(pc.getApiTokenAlias(), superUserApiKey);
                        if (storeResult.failed()) {
                            monitor.warning("Bootstrap: Failed to store API key override in Vault — %s"
                                    .formatted(storeResult.getFailureDetail()));
                        }
                    });
        }

        monitor.info("Super-user '%s' created successfully.".formatted(superUserParticipantId));

        return Response.ok(Map.of(
                "status", "created",
                "participantId", superUserParticipantId,
                "apiKey", apiKey
        )).build();
    }

    /**
     * Ensures a ParticipantContextConfiguration exists for the super-user.
     * Uses save() which is idempotent — safe to call even if the config already exists.
     */
    private void ensureParticipantContextConfig() {
        var configSaveResult = participantContextConfigService.save(
                ParticipantContextConfiguration.Builder.newInstance()
                        .participantContextId(superUserParticipantId)
                        .privateEntry(VAULT_CONFIG_KEY, buildVaultConfigJson())
                        .build());
        if (configSaveResult.failed()) {
            monitor.warning("Bootstrap: Failed to save ParticipantContextConfiguration for super-user — %s"
                    .formatted(configSaveResult.getFailureDetail()));
        } else {
            monitor.info("ParticipantContextConfiguration saved for super-user.");
        }
    }

    /**
     * Builds a JSON string compatible with HashicorpVaultSettings deserialization.
     * The structure is: {"config":{"vaultUrl":"..."},"credentials":{"token":"..."}}
     */
    private String buildVaultConfigJson() {
        var safeUrl = vaultUrl != null ? vaultUrl : "";
        var safeToken = vaultToken != null ? vaultToken : "";
        var safePath = vaultSecretPath != null ? vaultSecretPath : "/v1/secret";
        return "{\"config\":{\"vaultUrl\":\"" + safeUrl + "\",\"secretPath\":\"" + safePath + "\"}," +
                "\"credentials\":{\"token\":\"" + safeToken + "\"}}";
    }
}
