package com.psnc.connector.policy.deployment;

import org.junit.jupiter.api.Test;
import org.yaml.snakeyaml.Yaml;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Map;
import java.util.TreeMap;

import static org.assertj.core.api.Assertions.assertThat;

/** EDC trusts an issuer configured without types for every type, so each one must name them; a data space's catalog and connectors trust the same. */
class TrustedIssuersTest {

    private static final String PREFIX = "EDC_IAM_TRUSTEDISSUER_";

    @Test
    void everyIssuerNamesItsTypes_andADataspaceAgreesOnThem() throws IOException {
        var vars = repoRoot().resolve("deployment/vars");
        try (var environments = Files.list(vars)) {
            for (var environment : environments.filter(Files::isDirectory).filter(dir -> Files.exists(dir.resolve("federated-catalog-vars.yaml"))).toList()) {
                var catalog = issuers(environment.resolve("federated-catalog-vars.yaml"));
                assertThat(catalog).as("%s", environment.getFileName()).isNotEmpty();
                try (var files = Files.list(environment)) {
                    for (var connector : files.filter(f -> f.getFileName().toString().matches(".*connector.*-vars\\.yaml")).toList()) {
                        assertThat(issuers(connector)).as("%s", connector).isEqualTo(catalog);
                    }
                }
            }
        }
    }

    private static Map<String, String> issuers(Path file) throws IOException {
        var settings = new TreeMap<String, String>();
        collect(new Yaml().load(Files.readString(file)), settings);
        settings.keySet().stream().filter(key -> key.endsWith("_ID")).forEach(id ->
                assertThat(settings.get(id.replaceFirst("_ID$", "_SUPPORTEDTYPES"))).as("types of %s in %s", id, file).contains("Credential'"));
        return settings;
    }

    private static void collect(Object node, Map<String, String> settings) {
        if (node instanceof Map<?, ?> map) {
            map.forEach((key, value) -> {
                assertThat(key).as("the deprecated setting trusts issuers for every type").isNotEqualTo("EDC_TRUSTED_ISSUERS");
                // PROPERTIES say where the schemas are, not whom to trust; only a connector needs them, to build policies
                if (String.valueOf(key).startsWith(PREFIX) && !String.valueOf(key).endsWith("_PROPERTIES")) {
                    settings.put(String.valueOf(key), String.valueOf(value));
                }
                collect(value, settings);
            });
        }
    }

    private static Path repoRoot() {
        var dir = Path.of("").toAbsolutePath();
        while (dir != null) {
            if (Files.isDirectory(dir.resolve("deployment/vars"))) {
                return dir;
            }
            dir = dir.getParent();
        }
        throw new IllegalStateException("deployment/vars not found above " + Path.of("").toAbsolutePath());
    }
}
