package com.psnc.connector.policy.deployment;

import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.yaml.snakeyaml.Yaml;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * The catalog and the connectors of one dataspace evaluate the same policies with the same code, so they
 * must use the same credential profile (contract, invariant 10).
 */
class CredentialProfileConsistencyTest {

    private static final String PROFILE_KEY = "PSNC_POLICY_CREDENTIAL_PROFILE";
    private static final String DEFAULT_PROFILE = "dsh";
    private static final String DATASPACE_ID_KEY = "PSNC_POLICY_DATASPACE_ID";
    private static final String CATALOG_ROLE_KEY = "PSNC_POLICY_CATALOG_ROLE";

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

        for (var connector : connectors(dir)) {
            assertThat(profile(connector)).as("%s vs federated-catalog-vars.yaml", connector.getFileName())
                    .isEqualTo(catalogProfile);
        }
    }

    /** Without them any iSHARE dataspace counts as membership and the catalog is not recognised by its role. */
    @ParameterizedTest
    @ValueSource(strings = {
            "edc-connector-instances-bst2-sage-staging-paas",
            "edc-connector-instances-bst2-sage-paas"})
    void sageNamesItsDataspaceAndCatalogRole(String environment) throws IOException {
        var dir = repoRoot().resolve("deployment/vars").resolve(environment);
        var dataspaceId = Optional.of("https://schemas.gdds.eu/dataspaces/sage");

        assertThat(setting(dir.resolve("federated-catalog-vars.yaml"), DATASPACE_ID_KEY)).isEqualTo(dataspaceId);
        for (var connector : connectors(dir)) {
            assertThat(setting(connector, DATASPACE_ID_KEY)).as("%s", connector.getFileName()).isEqualTo(dataspaceId);
            assertThat(setting(connector, CATALOG_ROLE_KEY)).as("%s", connector.getFileName())
                    .contains("https://schemas.gdds.eu/roles/FederatedCatalog");
        }
    }

    private static List<Path> connectors(Path dir) throws IOException {
        try (var files = Files.list(dir)) {
            var connectors = files.filter(f -> f.getFileName().toString().matches(".*connector.*-vars\\.yaml")).toList();
            assertThat(connectors).as("connector vars in %s", dir.getFileName()).isNotEmpty();
            return connectors;
        }
    }

    private static String profile(Path file) throws IOException {
        return setting(file, PROFILE_KEY).orElse(DEFAULT_PROFILE);
    }

    private static Optional<String> setting(Path file, String key) throws IOException {
        return find(new Yaml().load(Files.readString(file)), key);
    }

    private static Optional<String> find(Object node, String key) {
        if (!(node instanceof java.util.Map<?, ?> map)) {
            return Optional.empty();
        }
        if (map.get(key) != null) {
            return Optional.of(String.valueOf(map.get(key)));
        }
        return map.values().stream().map(nested -> find(nested, key)).flatMap(Optional::stream).findFirst();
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
