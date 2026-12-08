package pl.psnc.edc.extension.settings;

import jakarta.json.JsonValue;
import org.eclipse.edc.spi.result.Result;

import java.util.function.Function;
import java.util.function.Supplier;
import java.util.regex.Pattern;

/**
 * A setting a participant may change at runtime. A value setting has one key, holds JSON and may default to the
 * connector configuration; secret settings match a key pattern, hold a string kept in the vault and are never
 * read back through the API.
 */
public record SettingDefinition(String key, Pattern keyPattern, boolean sensitive,
                                Function<JsonValue, Result<Void>> validator, Supplier<JsonValue> defaultValue) {

    public static SettingDefinition value(String key, Function<JsonValue, Result<Void>> validator, Supplier<JsonValue> defaultValue) {
        return new SettingDefinition(key, null, false, validator, defaultValue);
    }

    public static SettingDefinition secret(Pattern keyPattern) {
        return new SettingDefinition(null, keyPattern, true, value -> value.getValueType() == JsonValue.ValueType.STRING
                && !value.toString().equals("\"\"") ? Result.success() : Result.failure("a secret is a non-empty string"), () -> null);
    }

    boolean matches(String candidate) {
        return key != null ? key.equals(candidate) : keyPattern.matcher(candidate).matches();
    }
}
