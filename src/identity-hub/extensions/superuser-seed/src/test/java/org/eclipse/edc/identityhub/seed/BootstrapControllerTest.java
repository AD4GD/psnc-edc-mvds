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

import jakarta.ws.rs.core.Response;
import org.eclipse.edc.identityhub.spi.participantcontext.IdentityHubParticipantContextService;
import org.eclipse.edc.identityhub.spi.participantcontext.model.CreateParticipantContextResponse;
import org.eclipse.edc.identityhub.spi.participantcontext.model.IdentityHubParticipantContext;
import org.eclipse.edc.participantcontext.spi.config.service.ParticipantContextConfigService;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.result.Result;
import org.eclipse.edc.spi.result.ServiceResult;
import org.eclipse.edc.spi.security.Vault;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class BootstrapControllerTest {

    private static final String SUPER_USER = "super-user";
    private static final String API_TOKEN_ALIAS = "super-user-apikey";
    private static final String VAULT_PROBE_KEY = "__vault_health_probe__";
    private static final String OVERRIDE_KEY = "c3VwZXItdXNlcgo=.custom-key";

    private final IdentityHubParticipantContextService participantContextService = mock();
    private final ParticipantContextConfigService participantContextConfigService = mock();
    private final Vault vault = mock();
    private final Monitor monitor = mock();

    private BootstrapController controller;

    @BeforeEach
    void setup() {
        when(participantContextConfigService.save(any())).thenReturn(ServiceResult.success());
        controller = controllerWith(null, false);
    }

    @Test
    void bootstrap_createsSuperUser() {
        givenSuperUserMissing();
        givenVaultReachable();
        givenCreateSucceeds();

        var response = controller.bootstrap(false);

        assertThat(response.getStatus()).isEqualTo(200);
        var body = (Map<?, ?>) response.getEntity();
        assertThat(body.get("status")).isEqualTo("created");
        assertThat(body.get("apiKey")).isEqualTo("generated-api-key");

        verify(participantContextService).createParticipantContext(any());
        verify(participantContextConfigService).save(any());
    }

    @Test
    void bootstrap_returnsOkWhenSuperUserAlreadyExists() {
        givenSuperUserExists();

        var response = controller.bootstrap(false);

        assertThat(response.getStatus()).isEqualTo(200);
        var body = (Map<?, ?>) response.getEntity();
        assertThat(body.get("status")).isEqualTo("already_exists");

        verify(participantContextService, never()).createParticipantContext(any());
        verify(vault, never()).storeSecret(eq(VAULT_PROBE_KEY), any());
    }

    @Test
    void bootstrap_failsWhenExistingSuperUserConfigCannotBeSaved() {
        givenSuperUserExists();
        when(participantContextConfigService.save(any())).thenReturn(ServiceResult.unexpected("db down"));

        var response = controller.bootstrap(false);

        assertThat(response.getStatus()).isEqualTo(500);
        var body = (Map<?, ?>) response.getEntity();
        assertThat(body.get("status")).isEqualTo("error");
        assertThat(body.get("detail")).asString().contains("db down");
    }

    @Test
    void bootstrap_returns503WhenVaultUnavailable() {
        givenSuperUserMissing();
        when(vault.storeSecret(eq(VAULT_PROBE_KEY), any())).thenReturn(Result.failure("connection refused"));

        var response = controller.bootstrap(false);

        assertThat(response.getStatus()).isEqualTo(Response.Status.SERVICE_UNAVAILABLE.getStatusCode());
        verify(participantContextService, never()).createParticipantContext(any());
    }

    @Test
    void bootstrap_returns500WhenCreationFailsAndNothingWasPersisted() {
        givenSuperUserMissing();
        givenVaultReachable();
        when(participantContextService.createParticipantContext(any()))
                .thenReturn(ServiceResult.badRequest("some error"));

        var response = controller.bootstrap(false);

        assertThat(response.getStatus()).isEqualTo(500);
        var body = (Map<?, ?>) response.getEntity();
        assertThat(body.get("status")).isEqualTo("error");
        assertThat(body.get("message")).asString().contains("Nothing was created");
        verify(participantContextService, never()).deleteParticipantContext(any());
    }

    // EDC commits the context even when createParticipantContext reports a failure,
    // which is what used to leave a half-created super-user behind.
    @Test
    void bootstrap_removesThePartialContextWhenCreationFailsAfterPersisting() {
        givenSuperUserMissingThenPresent();
        givenVaultReachable();
        when(participantContextService.createParticipantContext(any()))
                .thenReturn(ServiceResult.unexpected("sts provisioning failed"));
        when(participantContextService.deleteParticipantContext(eq(SUPER_USER))).thenReturn(ServiceResult.success());

        var response = controller.bootstrap(false);

        assertThat(response.getStatus()).isEqualTo(500);
        var body = (Map<?, ?>) response.getEntity();
        assertThat(body.get("message")).asString().contains("rolled back");
        verify(participantContextService).deleteParticipantContext(eq(SUPER_USER));
    }

    @Test
    void bootstrap_rollsBackWhenConfigSaveFails() {
        givenSuperUserMissingThenPresent();
        givenVaultReachable();
        givenCreateSucceeds();
        when(participantContextConfigService.save(any())).thenReturn(ServiceResult.unexpected("config store down"));
        when(participantContextService.deleteParticipantContext(eq(SUPER_USER))).thenReturn(ServiceResult.success());

        var response = controller.bootstrap(false);

        assertThat(response.getStatus()).isEqualTo(500);
        var body = (Map<?, ?>) response.getEntity();
        assertThat(body.get("message")).asString().contains("rolled back");
        verify(participantContextService).deleteParticipantContext(eq(SUPER_USER));
    }

    @Test
    void bootstrap_rollsBackWhenApiKeyOverrideCannotBeStored() {
        controller = controllerWith(OVERRIDE_KEY, false);
        givenSuperUserMissingThenPresent();
        givenVaultReachable();
        givenCreateSucceeds();
        when(vault.storeSecret(eq(SUPER_USER), eq(API_TOKEN_ALIAS), eq(OVERRIDE_KEY)))
                .thenReturn(Result.failure("vault sealed"));
        when(participantContextService.deleteParticipantContext(eq(SUPER_USER))).thenReturn(ServiceResult.success());

        var response = controller.bootstrap(false);

        assertThat(response.getStatus()).isEqualTo(500);
        verify(participantContextService).deleteParticipantContext(eq(SUPER_USER));
    }

    @Test
    void bootstrap_reportsWhenRollbackItselfFails() {
        givenSuperUserMissingThenPresent();
        givenVaultReachable();
        givenCreateSucceeds();
        when(participantContextConfigService.save(any())).thenReturn(ServiceResult.unexpected("config store down"));
        when(participantContextService.deleteParticipantContext(eq(SUPER_USER)))
                .thenReturn(ServiceResult.unexpected("delete failed"));

        var response = controller.bootstrap(false);

        assertThat(response.getStatus()).isEqualTo(500);
        var body = (Map<?, ?>) response.getEntity();
        assertThat(body.get("message")).asString().contains("partial state");
        assertThat(body.get("detail")).asString().contains("delete failed");
    }

    @Test
    void bootstrap_storesApiKeyOverrideInTheParticipantVaultPartition() {
        controller = controllerWith(OVERRIDE_KEY, false);
        givenSuperUserMissingThenPresent();
        givenVaultReachable();
        givenCreateSucceeds();
        when(vault.storeSecret(eq(SUPER_USER), eq(API_TOKEN_ALIAS), eq(OVERRIDE_KEY))).thenReturn(Result.success());

        var response = controller.bootstrap(false);

        assertThat(response.getStatus()).isEqualTo(200);
        var body = (Map<?, ?>) response.getEntity();
        assertThat(body.get("apiKey")).isEqualTo(OVERRIDE_KEY);
        verify(vault).storeSecret(eq(SUPER_USER), eq(API_TOKEN_ALIAS), eq(OVERRIDE_KEY));
    }

    @Test
    void bootstrap_refusesForceWhenOverwriteDisabled() {
        givenSuperUserExists();

        var response = controller.bootstrap(true);

        assertThat(response.getStatus()).isEqualTo(Response.Status.FORBIDDEN.getStatusCode());
        verify(participantContextService, never()).deleteParticipantContext(any());
        verify(participantContextService, never()).createParticipantContext(any());
    }

    @Test
    void bootstrap_recreatesSuperUserWhenForcedAndOverwriteEnabled() {
        controller = controllerWith(null, true);
        givenSuperUserExists();
        givenVaultReachable();
        when(participantContextService.deleteParticipantContext(eq(SUPER_USER))).thenReturn(ServiceResult.success());
        givenCreateSucceeds();

        var response = controller.bootstrap(true);

        assertThat(response.getStatus()).isEqualTo(200);
        var body = (Map<?, ?>) response.getEntity();
        assertThat(body.get("status")).isEqualTo("recreated");
        verify(participantContextService).deleteParticipantContext(eq(SUPER_USER));
        verify(participantContextService).createParticipantContext(any());
    }

    @Test
    void bootstrap_doesNotCreateWhenForcedDeleteFails() {
        controller = controllerWith(null, true);
        givenSuperUserExists();
        givenVaultReachable();
        when(participantContextService.deleteParticipantContext(eq(SUPER_USER)))
                .thenReturn(ServiceResult.unexpected("still referenced"));

        var response = controller.bootstrap(true);

        assertThat(response.getStatus()).isEqualTo(500);
        verify(participantContextService, never()).createParticipantContext(any());
    }

    private BootstrapController controllerWith(String apiKeyOverride, boolean overwriteEnabled) {
        return new BootstrapController(participantContextService, participantContextConfigService,
                vault, monitor, SUPER_USER, apiKeyOverride, "http://vault:8200", "root", "/v1/secret",
                overwriteEnabled);
    }

    private void givenSuperUserMissing() {
        when(participantContextService.getParticipantContext(eq(SUPER_USER)))
                .thenReturn(ServiceResult.notFound("not found"));
    }

    // The override path reads the context back after creating it.
    private void givenSuperUserMissingThenPresent() {
        when(participantContextService.getParticipantContext(eq(SUPER_USER)))
                .thenReturn(ServiceResult.notFound("not found"))
                .thenReturn(ServiceResult.success(superUserContext()));
    }

    private void givenSuperUserExists() {
        when(participantContextService.getParticipantContext(eq(SUPER_USER)))
                .thenReturn(ServiceResult.success(superUserContext()));
    }

    private void givenVaultReachable() {
        when(vault.storeSecret(eq(VAULT_PROBE_KEY), any())).thenReturn(Result.success());
        when(vault.deleteSecret(eq(VAULT_PROBE_KEY))).thenReturn(Result.success());
    }

    private void givenCreateSucceeds() {
        when(participantContextService.createParticipantContext(any()))
                .thenReturn(ServiceResult.success(new CreateParticipantContextResponse("generated-api-key", null, null)));
    }

    private IdentityHubParticipantContext superUserContext() {
        return IdentityHubParticipantContext.Builder.newInstance()
                .participantContextId(SUPER_USER)
                .did("did:web:super-user")
                .apiTokenAlias(API_TOKEN_ALIAS)
                .build();
    }
}
