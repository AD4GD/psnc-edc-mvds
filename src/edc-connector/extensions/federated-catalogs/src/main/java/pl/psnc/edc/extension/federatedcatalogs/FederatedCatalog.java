package pl.psnc.edc.extension.federatedcatalogs;

import jakarta.json.Json;
import jakarta.json.JsonObject;
import jakarta.json.JsonValue;
import org.eclipse.edc.spi.result.Result;

import java.net.URI;
import java.util.HashSet;
import java.util.List;
import java.util.regex.Pattern;

/**
 * A Federated Catalog the participant queries: {@code dsp} through the DSP endpoint with this connector's
 * credentials (address = its DSP endpoint, id = its DID, read from the catalog's description when left out), or {@code api-key} through its catalog API with a key
 * (address = the catalog, its catalog API or the API's request endpoint, the key a secret setting); the latter sees
 * public offers only. {@code name} is the stable identifier (API path, secret key), {@code label} what people read.
 */
public record FederatedCatalog(String name, String label, String type, String address, String id) {

    public static final String SETTING = "federatedCatalogs";
    public static final String DSP = "dsp";
    public static final String API_KEY = "api-key";
    static final String DSP_VERSION = "2025-1";
    public static final Pattern NAME = Pattern.compile("[a-z0-9][a-z0-9-]{0,62}");
    public static final Pattern API_KEY_SETTING = Pattern.compile(Pattern.quote(SETTING + ".") + NAME.pattern() + "\\.apiKey");

    public static String apiKeySetting(String name) {
        return SETTING + "." + name + ".apiKey";
    }

    public static List<FederatedCatalog> parse(JsonValue list) {
        return list.asJsonArray().getValuesAs(JsonObject.class).stream()
                .map(json -> new FederatedCatalog(json.getString("name"), json.getString("label", null), json.getString("type"),
                        json.getString("address"), json.getString("id", null)))
                .toList();
    }

    /** The catalog API's request endpoint: the address as given, its catalog API base, or the catalog itself. */
    public String apiKeyRequestUrl() {
        var base = address.replaceAll("/+$", "").replaceFirst("/v4/catalogs/request$", "");
        return (hasPath(base) ? base : base + "/api/catalog") + "/v4/catalogs/request";
    }

    /** The DSP endpoint: the address as given ({@code .../api/dsp/2025-1}), the DSP base ({@code .../api/dsp}) or the catalog itself. */
    public String dspAddress() {
        var base = address.replaceAll("/+$", "");
        if (!hasPath(base)) {
            return base + "/api/dsp/" + DSP_VERSION;
        }
        return base.endsWith("/api/dsp") ? base + "/" + DSP_VERSION : base;
    }

    /** Where the catalog describes itself (DID, endpoints): next to DSP's {@code /.well-known/dspace-version}. */
    public String infoUrl() {
        var dsp = dspAddress();
        var dspBase = dsp.endsWith("/" + DSP_VERSION) ? dsp.substring(0, dsp.length() - DSP_VERSION.length() - 1) : dsp;
        return dspBase + "/.well-known/federated-catalog";
    }

    public boolean hasId() {
        return id != null && !id.isBlank();
    }

    private static boolean hasPath(String url) {
        var path = URI.create(url).getPath();
        return path != null && !path.isEmpty();
    }

    public static Result<Void> validate(JsonValue list) {
        if (list.getValueType() != JsonValue.ValueType.ARRAY) {
            return Result.failure("a list of catalogs");
        }
        var names = new HashSet<String>();
        var labels = new HashSet<String>();
        for (var item : list.asJsonArray()) {
            if (item.getValueType() != JsonValue.ValueType.OBJECT) {
                return Result.failure("each catalog is an object");
            }
            var json = item.asJsonObject();
            var name = json.getString("name", "");
            if (!NAME.matcher(name).matches()) {
                return Result.failure("name '%s' is not lower-case letters, digits and dashes".formatted(name));
            }
            if (!names.add(name)) {
                return Result.failure("name '%s' is used twice".formatted(name));
            }
            var label = json.getString("label", name);
            if (label.isBlank() || label.length() > 100) {
                return Result.failure("label of '%s' is 1 to 100 characters".formatted(name));
            }
            if (!labels.add(label.trim().toLowerCase(java.util.Locale.ROOT))) {
                return Result.failure("label '%s' is used twice".formatted(label));
            }
            var type = json.getString("type", "");
            if (!DSP.equals(type) && !API_KEY.equals(type)) {
                return Result.failure("type of '%s' is '%s' or '%s'".formatted(name, DSP, API_KEY));
            }
            if (!isHttpUrl(json.getString("address", ""))) {
                return Result.failure("address of '%s' is an http(s) URL".formatted(name));
            }
        }
        return Result.success();
    }

    public JsonObject toJson() {
        var json = Json.createObjectBuilder().add("name", name).add("type", type).add("address", address);
        if (label != null) {
            json.add("label", label);
        }
        if (hasId()) {
            json.add("id", id);
        }
        return json.build();
    }

    private static boolean isHttpUrl(String address) {
        try {
            var uri = URI.create(address);
            return ("http".equals(uri.getScheme()) || "https".equals(uri.getScheme())) && uri.getHost() != null;
        } catch (IllegalArgumentException e) {
            return false;
        }
    }
}
