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
import jakarta.ws.rs.DefaultValue;
import jakarta.ws.rs.POST;
import jakarta.ws.rs.Path;
import jakarta.ws.rs.Produces;
import jakarta.ws.rs.QueryParam;
import jakarta.ws.rs.core.MediaType;
import jakarta.ws.rs.core.Response;
import org.eclipse.edc.identityhub.spi.authentication.ServicePrincipal;
import org.eclipse.edc.identityhub.spi.participantcontext.IdentityHubParticipantContextService;
import org.eclipse.edc.identityhub.spi.participantcontext.model.KeyDescriptor;
import org.eclipse.edc.identityhub.spi.participantcontext.model.ParticipantManifest;
import org.eclipse.edc.participantcontext.spi.config.model.ParticipantContextConfiguration;
import org.eclipse.edc.participantcontext.spi.config.service.ParticipantContextConfigService;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.result.ServiceResult;
import org.eclipse.edc.spi.security.Vault;

import java.util.List;
import java.util.Map;

/**
 * Bootstrap controller for creating the Identity Hub super-user.
 * <p>
 * This endpoint is designed to be called by an external init script after all
 * infrastructure (Vault, database) is confirmed ready. Creation is all-or-nothing:
 * a failure in any step undoes the participant context, so a retry starts from a
 * clean state instead of tripping over a half-created super-user.
 * <p>
 * No authentication is required, so {@code force} — the only destructive path — is
 * additionally gated on a runtime setting that is off by default.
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
    private final boolean overwriteEnabled;

    public BootstrapController(IdentityHubParticipantContextService participantContextService,
                               ParticipantContextConfigService participantContextConfigService,
                               Vault vault,
                               Monitor monitor,
                               String superUserParticipantId,
                               String superUserApiKey,
                               String vaultUrl,
                               String vaultToken,
                               String vaultSecretPath,
                               boolean overwriteEnabled) {
        this.participantContextService = participantContextService;
        this.participantContextConfigService = participantContextConfigService;
        this.vault = vault;
        this.monitor = monitor;
        this.superUserParticipantId = superUserParticipantId;
        this.superUserApiKey = superUserApiKey;
        this.vaultUrl = vaultUrl;
        this.vaultToken = vaultToken;
        this.vaultSecretPath = vaultSecretPath;
        this.overwriteEnabled = overwriteEnabled;
    }

    /**
     * Creates the super-user participant context.
     * <p>
     * Returns:
     * - 200 with API key if the super-user was created or recreated
     * - 200 with a message if the super-user already exists and {@code force} is not set
     * - 403 if {@code force} is requested but not enabled in the runtime configuration
     * - 500 if any step fails; nothing is left behind
     * - 503 if Vault is not reachable
     *
     * @param force delete an existing super-user and create it again. Destructive: the
     *              old participant context and its keys are gone.
     */
    @POST
    public Response bootstrap(@QueryParam("force") @DefaultValue("false") boolean force) {
        monitor.info("Bootstrap endpoint called (force=%s) — checking super-user status...".formatted(force));

        var exists = participantContextService.getParticipantContext(superUserParticipantId).succeeded();

        if (exists && !force) {
            monitor.info("Super-user '%s' already exists — ensuring ParticipantContextConfiguration is present.".formatted(superUserParticipantId));
            var configResult = saveParticipantContextConfig();
            if (configResult.failed()) {
                return error(Response.Status.INTERNAL_SERVER_ERROR,
                        "Super-user exists but its ParticipantContextConfiguration could not be saved. " +
                                "Without it the vault cannot resolve this participant's secrets.",
                        configResult.getFailureDetail());
            }
            return Response.ok(Map.of(
                    "status", "already_exists",
                    "participantId", superUserParticipantId,
                    "message", "Super-user already exists. Use the configured API key, or call again with ?force=true to recreate it."
            )).build();
        }

        if (exists && !overwriteEnabled) {
            monitor.warning("Bootstrap: force=true refused — overwriting the super-user is disabled.");
            return error(Response.Status.FORBIDDEN,
                    "Recreating the super-user is disabled. Set 'edc.ih.api.superuser.overwrite.enabled=true' " +
                            "on the Identity Hub and restart it before retrying.",
                    null);
        }

        var vaultCheck = probeVault();
        if (vaultCheck != null) {
            return vaultCheck;
        }

        if (exists) {
            monitor.warning("Bootstrap: deleting existing super-user '%s' before recreating it (force=true).".formatted(superUserParticipantId));
            var deleteResult = participantContextService.deleteParticipantContext(superUserParticipantId);
            if (deleteResult.failed()) {
                return error(Response.Status.INTERNAL_SERVER_ERROR,
                        "Failed to delete the existing super-user; nothing was changed.",
                        deleteResult.getFailureDetail());
            }
        }

        return createSuperUser(force);
    }

    /**
     * Creates the super-user and everything it needs. Any failure after the participant
     * context exists deletes it again, so the caller can simply retry.
     */
    private Response createSuperUser(boolean recreated) {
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
            // EDC wraps the create in a transaction that only rolls back on a thrown
            // exception, so a returned failure can still leave the context committed.
            return undoAndFail("create the super-user", result.getFailureDetail());
        }

        // The multi-tenant vault needs this to resolve secrets for the new participant.
        var configResult = saveParticipantContextConfig();
        if (configResult.failed()) {
            return undoAndFail("save the ParticipantContextConfiguration", configResult.getFailureDetail());
        }

        var apiKey = result.getContent().apiKey();
        if (superUserApiKey != null) {
            var overrideResult = storeApiKeyOverride();
            if (overrideResult.failed()) {
                return undoAndFail("store the configured API key in the vault", overrideResult.getFailureDetail());
            }
            apiKey = superUserApiKey;
        }

        monitor.info("Super-user '%s' %s successfully.".formatted(superUserParticipantId, recreated ? "recreated" : "created"));

        return Response.ok(Map.of(
                "status", recreated ? "recreated" : "created",
                "participantId", superUserParticipantId,
                "apiKey", apiKey
        )).build();
    }

    /**
     * Replaces the generated API token with the configured one. The alias is read back
     * from the stored context, and the write is scoped to the participant's vault
     * partition — the same place {@code ParticipantServicePrincipalResolver} reads from.
     */
    private ServiceResult<Void> storeApiKeyOverride() {
        var context = participantContextService.getParticipantContext(superUserParticipantId);
        if (context.failed()) {
            return ServiceResult.unexpected(context.getFailureDetail());
        }
        var alias = context.getContent().getApiTokenAlias();
        return ServiceResult.from(vault.storeSecret(superUserParticipantId, alias, superUserApiKey));
    }

    /**
     * Rolls the super-user back after a failed step. Deleting the participant context
     * also clears its API token from the vault; the configuration row is left behind
     * because the SPI has no delete, and a later create overwrites it anyway.
     */
    private Response undoAndFail(String failedStep, String detail) {
        monitor.severe("Bootstrap: could not %s — %s. Rolling the super-user back.".formatted(failedStep, detail));

        if (participantContextService.getParticipantContext(superUserParticipantId).failed()) {
            monitor.info("Bootstrap: nothing to roll back — no super-user was persisted.");
            return error(Response.Status.INTERNAL_SERVER_ERROR,
                    "Failed to %s. Nothing was created — fix the cause and call bootstrap again.".formatted(failedStep),
                    detail);
        }

        var undo = participantContextService.deleteParticipantContext(superUserParticipantId);
        if (undo.failed()) {
            monitor.severe("Bootstrap: rollback failed — %s. The super-user '%s' is left in a partial state and must be removed by hand."
                    .formatted(undo.getFailureDetail(), superUserParticipantId));
            return error(Response.Status.INTERNAL_SERVER_ERROR,
                    "Failed to %s, and rolling the super-user back also failed. It is left in a partial state.".formatted(failedStep),
                    "%s; rollback: %s".formatted(detail, undo.getFailureDetail()));
        }

        return error(Response.Status.INTERNAL_SERVER_ERROR,
                "Failed to %s. The super-user was rolled back — fix the cause and call bootstrap again.".formatted(failedStep),
                detail);
    }

    /**
     * Writes and removes a throwaway secret. Returns a response when the vault is
     * unusable, null when it is fine.
     */
    private Response probeVault() {
        var vaultCheck = vault.storeSecret(VAULT_PROBE_KEY, "probe");
        if (vaultCheck.failed()) {
            monitor.warning("Bootstrap: Vault is not reachable — %s".formatted(vaultCheck.getFailureDetail()));
            return error(Response.Status.SERVICE_UNAVAILABLE,
                    "Vault is not reachable. Ensure Vault is initialized and unsealed before calling bootstrap.",
                    vaultCheck.getFailureDetail());
        }
        vault.deleteSecret(VAULT_PROBE_KEY);
        return null;
    }

    private ServiceResult<Void> saveParticipantContextConfig() {
        var result = participantContextConfigService.save(
                ParticipantContextConfiguration.Builder.newInstance()
                        .participantContextId(superUserParticipantId)
                        .privateEntry(VAULT_CONFIG_KEY, buildVaultConfigJson())
                        .build());
        if (result.failed()) {
            monitor.severe("Bootstrap: Failed to save ParticipantContextConfiguration for super-user — %s"
                    .formatted(result.getFailureDetail()));
        } else {
            monitor.info("ParticipantContextConfiguration saved for super-user.");
        }
        return result;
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

    private Response error(Response.Status status, String message, String detail) {
        var body = detail == null
                ? Map.of("status", "error", "message", message)
                : Map.of("status", "error", "message", message, "detail", detail);
        return Response.status(status).entity(body).build();
    }
}
