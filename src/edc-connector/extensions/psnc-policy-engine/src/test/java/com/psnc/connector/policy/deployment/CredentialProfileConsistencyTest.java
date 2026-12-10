package com.psnc.connector.policy.deployment;

import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.yaml.snakeyaml.Yaml;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * The catalog and the connectors of one dataspace evaluate the same policies with the same code, so they
 * must use the same credential profile (contract, invariant 10).
 */
class CredentialProfileConsistencyTest {

    private static final String PROFILE_KEY = "PSNC_POLICY_CREDENTIAL_PROFILE";
    private static final String DEFAULT_PROFILE = "dsh";

    @ParameterizedTest
    @ValueSource(strings = {
            "edc-connector-instances-bst2-sage-staging-paas",
            "edc-connector-instances-bst2-sage-paas",
            "edc-connector-instances-bst2-ceads-staging-paas",
            "edc-connector-instances-bst2-ceads-paas",
            "edc-connector-instances-bst2-dcp-paas"})
    void catalogAndConnectorsUseTheSameProfile(String environment) throws IOException {
        var dir = repoRoot().resolve("deployment/vars").resolve(environment);
        var catalogProfile = profile(dir.resolve("federated-catalog-vars.yaml"));

        try (var files = Files.list(dir)) {
            var connectors = files.filter(f -> f.getFileName().toString().matches(".*connector.*-vars\\.yaml")).toList();
            assertThat(connectors).as("connector vars in %s", environment).isNotEmpty();
            for (var connector : connectors) {
                assertThat(profile(connector)).as("%s vs federated-catalog-vars.yaml", connector.getFileName())
                        .isEqualTo(catalogProfile);
            }
        }
    }

    private static String profile(Path file) throws IOException {
        return find(new Yaml().load(Files.readString(file))).orElse(DEFAULT_PROFILE);
    }

    private static Optional<String> find(Object node) {
        if (!(node instanceof java.util.Map<?, ?> map)) {
            return Optional.empty();
        }
        if (map.get(PROFILE_KEY) != null) {
            return Optional.of(String.valueOf(map.get(PROFILE_KEY)));
        }
        return map.values().stream().map(CredentialProfileConsistencyTest::find).flatMap(Optional::stream).findFirst();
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
