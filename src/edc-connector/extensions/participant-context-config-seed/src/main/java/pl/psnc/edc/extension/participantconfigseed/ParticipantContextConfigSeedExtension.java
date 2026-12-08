/*
 *  Copyright (c) 2026 PSNC
 *
 *  This program and the accompanying materials are made available under the
 *  terms of the Apache License, Version 2.0 which is available at
 *  https://www.apache.org/licenses/LICENSE-2.0
 *
 *  SPDX-License-Identifier: Apache-2.0
 *
 */

package pl.psnc.edc.extension.participantconfigseed;

import org.eclipse.edc.participantcontext.spi.config.model.ParticipantContextConfiguration;
import org.eclipse.edc.participantcontext.spi.config.store.ParticipantContextConfigStore;
import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.runtime.metamodel.annotation.Setting;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;

import java.util.Map;
import java.util.TreeMap;

import static org.eclipse.edc.spi.system.ServiceExtensionContext.ANONYMOUS_PARTICIPANT;

/**
 * Seeds a {@link ParticipantContextConfiguration} for the runtime's (single) participant context into the
 * active {@link ParticipantContextConfigStore} at boot.
 * <p>
 * Background: the classic participant-context module contributes a read-only
 * {@code SingleParticipantContextConfigStore} that is fed directly from the connector properties. When a
 * persistent store (e.g. {@code participant-context-config-store-sql}) is also on the classpath it registers
 * as a non-default {@code ParticipantContextConfigStore} and shadows the classic bridge. The SQL store has
 * no row for the default participant context, so DCP token validation fails with
 * {@code "No configuration found for participant context <id>"}.
 * <p>
 * This extension writes that missing row, driven entirely from configuration so no manual management-API
 * call or init-script step is required. The seeded context id matches the id the classic
 * {@code SingleParticipantContextSupplier} resolves for incoming DSP requests, and the entries mirror the
 * connector's own configuration (including {@code edc.participant.id}/{@code edc.participant.did} used for
 * DID resolution and {@code edc.dataspace.profiles} used for profile resolution).
 * <p>
 * If the active store is read-only (i.e. only the classic in-memory bridge is present, as in a pure
 * memory-mode runtime) the store already serves the configuration and seeding is skipped.
 */
@Extension(value = ParticipantContextConfigSeedExtension.NAME)
public class ParticipantContextConfigSeedExtension implements ServiceExtension {

    public static final String NAME = "Participant Context Config Seed Extension";

    // ParticipantSettings.ENTRY_PREFIX
    static final String PARTICIPANT_SETTINGS_PREFIX = "psnc.settings.";

    @Setting(description = "Enables seeding of the participant context configuration into the persistent ParticipantContextConfigStore at boot",
            key = "edc.participant.config.seed.enabled", defaultValue = "true")
    private boolean enabled;

    @Setting(description = "Configures the participant id this runtime is operating on behalf of",
            key = "edc.participant.id", defaultValue = ANONYMOUS_PARTICIPANT)
    private String participantId;

    @Setting(description = "Configures the participant context id for the single participant runtime",
            key = "edc.participant.context.id", required = false)
    private String participantContextId;

    @Inject
    private ParticipantContextConfigStore configStore;

    @Inject
    private Monitor monitor;

    private Map<String, String> entries;

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public void initialize(ServiceExtensionContext context) {
        // Capture the full runtime configuration so the seeded participant-context config mirrors the
        // connector's own settings - exactly what the classic in-memory bridge does, but persisted.
        entries = new TreeMap<>(context.getConfig().getEntries());
    }

    @Override
    public void start() {
        if (!enabled) {
            monitor.debug("[%s] disabled via edc.participant.config.seed.enabled, skipping".formatted(NAME));
            return;
        }

        var contextId = participantContextId != null ? participantContextId : participantId;

        try {
            // upsert on every boot so the persisted config stays authoritative from the connector properties,
            // except the settings the participant changed at runtime (participant-settings extension)
            var existing = configStore.get(contextId);
            var seeded = new TreeMap<>(entries);
            if (existing != null) {
                existing.getEntries().forEach((key, value) -> {
                    if (key.startsWith(PARTICIPANT_SETTINGS_PREFIX)) {
                        seeded.put(key, value);
                    }
                });
            }
            var configuration = ParticipantContextConfiguration.Builder.newInstance()
                    .participantContextId(contextId)
                    .entries(seeded)
                    .build();
            var action = existing == null ? "seeded" : "refreshed";
            configStore.save(configuration);
            monitor.info("[%s] %s participant context configuration for '%s' (%d entries)".formatted(NAME, action, contextId, entries.size()));
        } catch (UnsupportedOperationException e) {
            // The active store is read-only (the classic SingleParticipantContextConfigStore). It already
            // serves the configuration from the connector properties, so there is nothing to seed.
            monitor.debug("[%s] ParticipantContextConfigStore is read-only; configuration is already provided by the classic bridge for '%s'".formatted(NAME, contextId));
        }
    }
}
