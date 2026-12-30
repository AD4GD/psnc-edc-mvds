package com.psnc.connector.policy.deployment;

import com.psnc.connector.policy.PolicyVocabulary;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.yaml.snakeyaml.Yaml;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * The catalog must declare the credential types its dataspace's connectors request by default. Where providers
 * cannot recognise it by its role (the dsh profile) it also declares its own type. The same registry feeds
 * {@code DefaultScopeMappingFunction}, so no connector may carry the catalog type. The catalog itself does not demand it
 * from consumers ({@code DefaultCredentialsRequiredIdentityService}).
 */
class FederatedCatalogScopesTest {

    private static final String SCOPES_PREFIX = "EDC_IAM_DCP_SCOPES_";
    private static final String VALUE_SUFFIX = "_VALUE";
    private static final String TYPE_SUFFIX = "_TYPE";
    private static final String FEDERATED_CATALOG_CREDENTIAL_SCOPE =
            "org.eclipse.dspace.dcp.vc.type:FederatedCatalogCredential:read";

    @ParameterizedTest
    @CsvSource({
            "edc-connector-instances-bst2-sage-staging-paas, false",
            "edc-connector-instances-bst2-sage-paas, false",
            "edc-connector-instances-bst2-ceads-staging-paas, true",
            "edc-connector-instances-bst2-ceads-paas, true",
            "edc-connector-instances-bst2-dcp-paas, true"})
    void catalogDeclaresTheConnectorDefaultsAndItsOwnTypeOnlyWithoutARole(String environment, boolean declaresOwnType) throws IOException {
        var dir = varsDir().resolve(environment);
        var expected = new HashSet<String>();
        try (var files = Files.list(dir)) {
            for (var file : files.filter(f -> f.getFileName().toString().matches(".*connector.*-vars\\.yaml")).toList()) {
                expected.addAll(defaultScopes(file));
            }
        }
        if (declaresOwnType) {
            expected.add(FEDERATED_CATALOG_CREDENTIAL_SCOPE);
        }

        assertThat(defaultScopes(dir.resolve("federated-catalog-vars.yaml")))
                .containsExactlyInAnyOrderElementsOf(expected);
    }

    @Test
    void catalogAccessListMatchesTheOneProvidersUse() throws IOException {
        var service = repoRoot().resolve(
                "src/shared-extensions/dcp-impl/src/main/java/org/eclipse/edc/demo/dcp/core/CallerDeclaredScopesPresentationRequestService.java");
        var matcher = Pattern.compile("FEDERATED_CATALOG_CREDENTIAL_TYPE = \"([^\"]+)\"").matcher(Files.readString(service));
        assertThat(matcher.find()).as("constant in %s", service).isTrue();

        assertThat(PolicyVocabulary.CATALOG_ACCESS_CREDENTIAL_TYPES).containsExactly(matcher.group(1));
    }

    private static Set<String> defaultScopes(Path file) throws IOException {
        var scopes = new HashSet<String>();
        collectDefaultScopes(new Yaml().load(Files.readString(file)), scopes);
        return scopes;
    }

    private static void collectDefaultScopes(Object node, Set<String> scopes) {
        if (!(node instanceof Map<?, ?> map)) {
            return;
        }
        map.values().forEach(nested -> collectDefaultScopes(nested, scopes));
        map.forEach((rawKey, value) -> {
            var key = String.valueOf(rawKey);
            if (key.startsWith(SCOPES_PREFIX) && key.endsWith(VALUE_SUFFIX)
                    && "default".equals(map.get(baseOf(key) + TYPE_SUFFIX))) {
                scopes.add(String.valueOf(value));
            }
        });
    }

    private static String baseOf(String key) {
        return key.substring(0, key.length() - VALUE_SUFFIX.length());
    }

    private static Path varsDir() {
        return repoRoot().resolve("deployment/vars");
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
