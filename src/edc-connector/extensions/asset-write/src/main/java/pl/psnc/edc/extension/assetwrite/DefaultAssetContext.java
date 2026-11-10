package pl.psnc.edc.extension.assetwrite;

import jakarta.json.Json;
import jakarta.json.JsonObject;
import jakarta.json.JsonValue;

import static org.eclipse.edc.jsonld.spi.JsonLdKeywords.CONTEXT;

/**
 * The default prefixes of an asset write, placed before the client's context so that the client's own
 * definitions win.
 */
final class DefaultAssetContext {

    // never fetched: registered as a cached document served from this jar
    static final String URL = "https://psnc.pl/edc/context/asset-default/v1";
    static final String RESOURCE = "document/asset-default-context.jsonld";

    private final JsonObject prefixes;

    DefaultAssetContext(JsonObject prefixes) {
        this.prefixes = prefixes;
    }

    static DefaultAssetContext load() {
        try (var reader = Json.createReader(DefaultAssetContext.class.getClassLoader().getResourceAsStream(RESOURCE))) {
            return new DefaultAssetContext(reader.readObject().getJsonObject(CONTEXT));
        }
    }

    JsonObject prefixes() {
        return prefixes;
    }

    JsonObject apply(JsonObject asset) {
        var context = asset.get(CONTEXT);
        if (context == null) {
            return asset;
        }
        return Json.createObjectBuilder(asset).add(CONTEXT, withDefaults(context)).build();
    }

    private JsonValue withDefaults(JsonValue context) {
        return switch (context.getValueType()) {
            // merged, not wrapped in an array: EDC adds its @vocab only to an object context
            case OBJECT -> {
                var merged = Json.createObjectBuilder(prefixes);
                context.asJsonObject().forEach(merged::add);
                yield merged.build();
            }
            // a URL keeps the v5beta schema satisfied, which accepts only strings in @context
            case ARRAY -> Json.createArrayBuilder().add(URL).addAll(Json.createArrayBuilder(context.asJsonArray())).build();
            default -> Json.createArrayBuilder().add(URL).add(context).build();
        };
    }
}
