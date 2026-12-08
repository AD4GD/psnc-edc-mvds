package pl.psnc.edc.extension.settings;

import jakarta.json.Json;
import jakarta.json.JsonObject;
import jakarta.json.JsonString;
import jakarta.json.JsonValue;
import org.eclipse.edc.participantcontext.spi.config.model.ParticipantContextConfiguration;
import org.eclipse.edc.participantcontext.spi.config.store.ParticipantContextConfigStore;
import org.eclipse.edc.spi.result.ServiceResult;
import org.eclipse.edc.spi.security.Vault;
import org.eclipse.edc.transaction.spi.TransactionContext;

import java.io.StringReader;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.concurrent.CopyOnWriteArrayList;

/**
 * Settings a participant changes at runtime, kept per participant context: values as entries of its
 * {@link ParticipantContextConfiguration} (under {@link #ENTRY_PREFIX}), secrets in the vault with an entry that only
 * says they are set. Extensions register the settings they read; nothing else can be written.
 */
public class ParticipantSettings {

    public static final String ENTRY_PREFIX = "psnc.settings.";
    private static final String SECRET_IS_SET = "set";

    private final List<SettingDefinition> definitions = new CopyOnWriteArrayList<>();
    private final ParticipantContextConfigStore configStore;
    private final Vault vault;
    private final TransactionContext transactionContext;

    public ParticipantSettings(ParticipantContextConfigStore configStore, Vault vault, TransactionContext transactionContext) {
        this.configStore = configStore;
        this.vault = vault;
        this.transactionContext = transactionContext;
    }

    public void register(SettingDefinition definition) {
        definitions.add(definition);
    }

    /** The participant's value of a setting, or its default; empty when it has neither. */
    public Optional<JsonValue> value(String participantContextId, String key) {
        var stored = entries(participantContextId).get(ENTRY_PREFIX + key);
        if (stored != null) {
            return Optional.of(parse(stored));
        }
        return definition(key).map(definition -> definition.defaultValue().get());
    }

    public Optional<String> secret(String participantContextId, String key) {
        return Optional.ofNullable(vault.resolveSecret(participantContextId, alias(key)));
    }

    /** A secret setting's value, for its participant to read back; empty for any key that is not a secret setting. */
    public Optional<String> revealSecret(String participantContextId, String key) {
        return definition(key).filter(SettingDefinition::sensitive).flatMap(definition -> secret(participantContextId, key));
    }

    /** Every setting the participant has, and every default it did not override; secrets only say they are set. */
    public JsonObject view(String participantContextId) {
        var view = Json.createObjectBuilder();
        entries(participantContextId).forEach((entry, stored) -> {
            if (!entry.startsWith(ENTRY_PREFIX)) {
                return;
            }
            var key = entry.substring(ENTRY_PREFIX.length());
            definition(key).ifPresent(definition -> view.add(key, definition.sensitive()
                    ? Json.createObjectBuilder().add("sensitive", true).add("set", true)
                    : Json.createObjectBuilder().add("value", parse(stored))));
        });
        var shown = view.build();
        var withDefaults = Json.createObjectBuilder(shown);
        definitions.stream()
                .filter(definition -> definition.key() != null && !shown.containsKey(definition.key()))
                .forEach(definition -> {
                    var defaultValue = definition.defaultValue().get();
                    if (defaultValue != null) {
                        withDefaults.add(definition.key(), Json.createObjectBuilder().add("value", defaultValue).add("default", true));
                    }
                });
        return withDefaults.build();
    }

    /**
     * Sets the given settings, all or none: a value replaces the stored one (a secret too, which is how it is
     * overwritten), {@code null} removes it and brings the default back.
     */
    public ServiceResult<JsonObject> update(String participantContextId, JsonObject changes) {
        for (var change : changes.entrySet()) {
            var definition = definition(change.getKey());
            if (definition.isEmpty()) {
                return ServiceResult.badRequest("Unknown setting '%s'".formatted(change.getKey()));
            }
            if (change.getValue().getValueType() != JsonValue.ValueType.NULL) {
                var valid = definition.get().validator().apply(change.getValue());
                if (valid.failed()) {
                    return ServiceResult.badRequest("Setting '%s': %s".formatted(change.getKey(), valid.getFailureDetail()));
                }
            }
        }
        return transactionContext.execute(() -> {
            var configuration = configStore.get(participantContextId);
            var entries = new HashMap<>(configuration == null ? Map.<String, String>of() : configuration.getEntries());
            for (var change : changes.entrySet()) {
                var failure = apply(participantContextId, change.getKey(), change.getValue(), entries);
                if (failure != null) {
                    return ServiceResult.<JsonObject>unexpected(failure);
                }
            }
            var builder = configuration == null
                    ? ParticipantContextConfiguration.Builder.newInstance().participantContextId(participantContextId)
                    : configuration.toBuilder();
            configStore.save(builder.entries(entries).build());
            return ServiceResult.success(view(participantContextId));
        });
    }

    private String apply(String participantContextId, String key, JsonValue value, Map<String, String> entries) {
        var entry = ENTRY_PREFIX + key;
        var remove = value.getValueType() == JsonValue.ValueType.NULL;
        if (definition(key).orElseThrow().sensitive()) {
            var result = remove
                    ? vault.deleteSecret(participantContextId, alias(key))
                    : vault.storeSecret(participantContextId, alias(key), ((JsonString) value).getString());
            if (result.failed() && !remove) {
                return "Could not store setting '%s': %s".formatted(key, result.getFailureDetail());
            }
        }
        if (remove) {
            entries.remove(entry);
        } else {
            entries.put(entry, definition(key).orElseThrow().sensitive() ? SECRET_IS_SET : value.toString());
        }
        return null;
    }

    private Map<String, String> entries(String participantContextId) {
        var configuration = configStore.get(participantContextId);
        return configuration == null ? Map.of() : configuration.getEntries();
    }

    private Optional<SettingDefinition> definition(String key) {
        return definitions.stream().filter(definition -> definition.matches(key)).findFirst();
    }

    private static String alias(String key) {
        return "psnc-settings-" + key;
    }

    private static JsonValue parse(String json) {
        try (var reader = Json.createReader(new StringReader(json))) {
            return reader.readValue();
        }
    }
}
