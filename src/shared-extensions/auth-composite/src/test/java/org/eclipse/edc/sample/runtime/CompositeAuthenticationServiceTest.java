package org.eclipse.edc.sample.runtime;

import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicInteger;

import org.eclipse.edc.api.auth.spi.ApiAuthenticationProvider;
import org.eclipse.edc.api.auth.spi.AuthenticationService;
import org.eclipse.edc.api.auth.spi.registry.ApiAuthenticationProviderRegistry;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.result.Result;
import org.eclipse.edc.spi.system.configuration.ConfigFactory;
import org.junit.jupiter.api.Test;

import com.fasterxml.jackson.databind.ObjectMapper;

import static org.assertj.core.api.Assertions.assertThat;

class CompositeAuthenticationServiceTest {

    private static final Map<String, List<String>> BEARER_HEADERS =
            Map.of("Authorization", List.of("Bearer a.b.c"));

    private final ObjectMapper mapper = new ObjectMapper();
    private final Monitor monitor = new Monitor() {
    };

    @Test
    void buildsEachDelegateOnce_acrossRequests() {
        var built = new AtomicInteger();
        ApiAuthenticationProvider provider = config -> {
            built.incrementAndGet();
            return Result.success(headers -> true);
        };

        var service = compositeOf(new String[]{ "custom" }, Map.of("custom", provider));

        assertThat(service.isAuthenticated(BEARER_HEADERS)).isTrue();
        assertThat(service.isAuthenticated(BEARER_HEADERS)).isTrue();
        assertThat(service.isAuthenticated(BEARER_HEADERS)).isTrue();

        // rebuilding per request would re-create the delegated provider's JWKS source (and its cache) every time
        assertThat(built).hasValue(1);
    }

    @Test
    void fallsThroughToTheNextType_whenOneDelegateCannotBeBuilt() {
        ApiAuthenticationProvider broken = config -> Result.failure("no key url configured");
        ApiAuthenticationProvider working = config -> Result.success(headers -> true);

        var service = compositeOf(new String[]{ "broken", "working" },
                Map.of("broken", broken, "working", working));

        assertThat(service.isAuthenticated(BEARER_HEADERS)).isTrue();
    }

    @Test
    void deniesWithoutFailing_whenTypeIsUnknown() {
        var service = compositeOf(new String[]{ "typo" }, Map.of());

        assertThat(service.isAuthenticated(BEARER_HEADERS)).isFalse();
    }

    @Test
    void deniesWhenDelegateThrows() {
        ApiAuthenticationProvider throwing = config -> Result.success(headers -> {
            throw new IllegalStateException("Header 'Authorization' not present");
        });

        var service = compositeOf(new String[]{ "throwing" }, Map.of("throwing", throwing));

        assertThat(service.isAuthenticated(BEARER_HEADERS)).isFalse();
    }

    private CompositeAuthenticationService compositeOf(String[] types, Map<String, ApiAuthenticationProvider> overrides) {
        return new CompositeAuthenticationService(types, emptyRegistry(), overrides, ConfigFactory.empty(), monitor, mapper);
    }

    private static ApiAuthenticationProviderRegistry emptyRegistry() {
        return new ApiAuthenticationProviderRegistry() {
            @Override
            public void register(String type, ApiAuthenticationProvider provider) {
            }

            @Override
            public ApiAuthenticationProvider resolve(String type) {
                return null;
            }
        };
    }
}
