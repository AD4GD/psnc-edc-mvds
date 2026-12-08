package pl.psnc.edc.extension.settings;

import jakarta.json.Json;
import jakarta.json.JsonValue;
import org.eclipse.edc.participantcontext.spi.config.model.ParticipantContextConfiguration;
import org.eclipse.edc.participantcontext.spi.config.store.ParticipantContextConfigStore;
import org.eclipse.edc.spi.result.Result;
import org.eclipse.edc.spi.security.Vault;
import org.eclipse.edc.transaction.spi.NoopTransactionContext;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;

import java.util.Map;
import java.util.regex.Pattern;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class ParticipantSettingsTest {

    private final ParticipantContextConfigStore store = mock(ParticipantContextConfigStore.class);
    private final Vault vault = mock(Vault.class);
    private final ParticipantSettings settings = new ParticipantSettings(store, vault, new NoopTransactionContext());

    @BeforeEach
    void setUp() {
        settings.register(SettingDefinition.value("list", value -> value.getValueType() == JsonValue.ValueType.ARRAY
                ? Result.success() : Result.failure("a list"), () -> Json.createArrayBuilder().add("from-config").build()));
        settings.register(SettingDefinition.secret(Pattern.compile("list\\.[a-z]+\\.key")));
        when(vault.storeSecret(anyString(), anyString(), anyString())).thenReturn(Result.success());
        when(vault.deleteSecret(anyString(), anyString())).thenReturn(Result.success());
    }

    @Test
    void view_showsTheDefaultUntilTheParticipantSetsAValue() {
        stored(Map.of("edc.participant.id", "did:web:me"));

        assertThat(settings.view("ctx").getJsonObject("list").getBoolean("default")).isTrue();
        assertThat(settings.value("ctx", "list")).contains(Json.createArrayBuilder().add("from-config").build());
    }

    @Test
    void update_keepsTheOtherEntriesAndHidesTheSecret() {
        stored(Map.of("edc.participant.id", "did:web:me"));

        var result = settings.update("ctx", Json.createObjectBuilder()
                .add("list", Json.createArrayBuilder().add("mine"))
                .add("list.fc.key", "s3cret").build());

        assertThat(result.succeeded()).isTrue();
        var saved = saved();
        assertThat(saved.getEntries())
                .containsEntry("edc.participant.id", "did:web:me")
                .containsEntry("psnc.settings.list", "[\"mine\"]")
                .containsEntry("psnc.settings.list.fc.key", "set");
        verify(vault).storeSecret("ctx", "psnc-settings-list.fc.key", "s3cret");
        assertThat(result.getContent().toString()).doesNotContain("s3cret");
    }

    @Test
    void view_saysASecretIsSetWithoutItsValue() {
        stored(Map.of("psnc.settings.list.fc.key", "set"));

        var view = settings.view("ctx");

        assertThat(view.getJsonObject("list.fc.key").getBoolean("set")).isTrue();
        assertThat(view.getJsonObject("list.fc.key").containsKey("value")).isFalse();
    }

    @Test
    void update_nullRemovesTheValueAndTheSecret() {
        stored(Map.of("psnc.settings.list", "[\"mine\"]", "psnc.settings.list.fc.key", "set"));

        settings.update("ctx", Json.createObjectBuilder().addNull("list").addNull("list.fc.key").build());

        assertThat(saved().getEntries()).doesNotContainKeys("psnc.settings.list", "psnc.settings.list.fc.key");
        verify(vault).deleteSecret("ctx", "psnc-settings-list.fc.key");
    }

    @Test
    void update_rejectsUnknownAndInvalidSettingsWithoutWritingAnything() {
        stored(Map.of());

        var unknown = settings.update("ctx", Json.createObjectBuilder().add("edc.participant.id", "did:web:evil").build());
        var invalid = settings.update("ctx", Json.createObjectBuilder()
                .add("list.fc.key", "s3cret").add("list", "not a list").build());

        assertThat(unknown.getFailureDetail()).contains("Unknown setting");
        assertThat(invalid.getFailureDetail()).contains("a list");
        verify(store, never()).save(any());
        verify(vault, never()).storeSecret(anyString(), anyString(), anyString());
    }

    private void stored(Map<String, String> entries) {
        when(store.get("ctx")).thenReturn(ParticipantContextConfiguration.Builder.newInstance()
                .participantContextId("ctx").entries(entries).build());
    }

    private ParticipantContextConfiguration saved() {
        var captor = ArgumentCaptor.forClass(ParticipantContextConfiguration.class);
        verify(store).save(captor.capture());
        return captor.getValue();
    }

    @Test
    void revealSecret_readsSecretSettingsOnly() {
        when(vault.resolveSecret(anyString(), anyString())).thenReturn("s3cret");

        assertThat(settings.revealSecret("ctx", "list.abc.key")).contains("s3cret");
        assertThat(settings.revealSecret("ctx", "list")).isEmpty();
        assertThat(settings.revealSecret("ctx", "edc.vault.token")).isEmpty();
    }
}
