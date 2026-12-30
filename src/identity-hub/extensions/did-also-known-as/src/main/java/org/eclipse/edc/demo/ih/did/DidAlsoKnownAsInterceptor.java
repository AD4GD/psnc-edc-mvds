package org.eclipse.edc.demo.ih.did;

import jakarta.json.Json;
import jakarta.json.JsonArray;
import jakarta.json.JsonObject;
import jakarta.json.JsonValue;
import jakarta.json.stream.JsonParsingException;
import jakarta.ws.rs.ext.Provider;
import jakarta.ws.rs.ext.WriterInterceptor;
import jakarta.ws.rs.ext.WriterInterceptorContext;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.Map;

/** Works on the serialized document, so it does not depend on how IH's model maps to JSON. */
@Provider
public class DidAlsoKnownAsInterceptor implements WriterInterceptor {

    private final Map<String, String> identifierByContext;

    public DidAlsoKnownAsInterceptor(Map<String, String> identifierByContext) {
        this.identifierByContext = identifierByContext;
    }

    static Map<String, String> parse(String configured) {
        var identifiers = new HashMap<String, String>();
        for (var pair : configured.split(",")) {
            var parts = pair.trim().split("=", 2);
            if (parts.length == 2 && !parts[0].isBlank() && !parts[1].isBlank()) {
                identifiers.put(parts[0].trim(), parts[1].trim());
            }
        }
        return identifiers;
    }

    @Override
    public void aroundWriteTo(WriterInterceptorContext context) throws IOException {
        if (identifierByContext.isEmpty()) {
            context.proceed();
            return;
        }
        var original = context.getOutputStream();
        var buffer = new ByteArrayOutputStream();
        context.setOutputStream(buffer);
        try {
            context.proceed();
        } finally {
            context.setOutputStream(original);
        }
        original.write(withAlsoKnownAs(buffer.toByteArray()));
    }

    private byte[] withAlsoKnownAs(byte[] document) {
        JsonObject json;
        try (var reader = Json.createReader(new ByteArrayInputStream(document))) {
            var value = reader.readValue();
            if (value.getValueType() != JsonValue.ValueType.OBJECT) {
                return document;
            }
            json = value.asJsonObject();
        } catch (JsonParsingException e) {
            return document;
        }
        var id = json.get("id") != null && json.get("id").getValueType() == JsonValue.ValueType.STRING ? json.getString("id") : null;
        var identifier = id == null ? null : identifierByContext.get(id.substring(id.lastIndexOf(':') + 1));
        if (identifier == null) {
            return document;
        }
        var alsoKnownAs = Json.createArrayBuilder();
        var present = false;
        if (json.get("alsoKnownAs") instanceof JsonArray existing) {
            existing.forEach(alsoKnownAs::add);
            present = existing.contains(Json.createValue(identifier));
        }
        if (!present) {
            alsoKnownAs.add(identifier);
        }
        return Json.createObjectBuilder(json).add("alsoKnownAs", alsoKnownAs).build().toString().getBytes(StandardCharsets.UTF_8);
    }
}
