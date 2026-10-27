package psnc;

import org.junit.jupiter.api.Test;

import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class JsonLdPathResolverTest {

    private static final String METADATA = "lax $.properties.\"https://w3id.org/edc/v0.0.1/ns/metadata\"";

    private final JsonLdPathResolver resolver = new JsonLdPathResolver(Map.of());

    @Test
    void resolve_expandsPrefixedSegments() {
        assertThat(resolver.resolve("metadata.dct:spatial"))
                .isEqualTo(METADATA + ".\"http://purl.org/dc/terms/spatial\"");
        assertThat(resolver.resolve("metadata.dct:spatial.dcat:bbox"))
                .isEqualTo(METADATA + ".\"http://purl.org/dc/terms/spatial\".\"http://www.w3.org/ns/dcat#bbox\"");
    }

    @Test
    void resolve_unprefixedSegmentsUseEdcNamespace() {
        assertThat(resolver.resolve("name")).isEqualTo("lax $.properties.\"https://w3id.org/edc/v0.0.1/ns/name\"");
    }

    @Test
    void resolve_keepsIndicesAndKeywords() {
        assertThat(resolver.resolve("metadata.dct:publisher.1.@id"))
                .isEqualTo(METADATA + ".\"http://purl.org/dc/terms/publisher\"[1].\"@id\"");
    }

    @Test
    void resolve_usesConfiguredNamespaces() {
        var customResolver = new JsonLdPathResolver(Map.of("ex", "http://example.org/vocab#"));

        assertThat(customResolver.resolve("metadata.ex:region")).endsWith(".\"http://example.org/vocab#region\"");
    }

    @Test
    void resolve_escapesQuotesInKeys() {
        var customResolver = new JsonLdPathResolver(Map.of("q", "http://example.org/\"quoted\"/"));

        assertThat(customResolver.resolve("metadata.q:x")).endsWith(".\"http://example.org/\\\"quoted\\\"/x\"");
    }

    @Test
    void resolve_rejectsUnknownPrefixAndBlankOrEmptySegments() {
        assertThatThrownBy(() -> resolver.resolve("metadata.unknown:field"))
                .isInstanceOf(IllegalArgumentException.class)
                .hasMessageContaining("unknown");
        assertThatThrownBy(() -> resolver.resolve(" ")).isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> resolver.resolve("metadata..dct:spatial")).isInstanceOf(IllegalArgumentException.class);
    }
}
