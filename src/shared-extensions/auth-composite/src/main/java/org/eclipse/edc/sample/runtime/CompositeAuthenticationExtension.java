
package org.eclipse.edc.sample.runtime;

import java.util.Arrays;
import java.util.Map;

import org.eclipse.edc.api.auth.delegated.DelegatedAuthenticationExtension;
import org.eclipse.edc.api.auth.delegated.DelegatedAuthenticationService;
import org.eclipse.edc.api.auth.spi.ApiAuthenticationProvider;
import org.eclipse.edc.api.auth.spi.AuthenticationService;
import org.eclipse.edc.api.auth.spi.registry.ApiAuthenticationProviderRegistry;
import org.eclipse.edc.keys.spi.KeyParserRegistry;
import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.runtime.metamodel.annotation.Setting;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.result.Result;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.eclipse.edc.spi.system.configuration.Config;
import org.eclipse.edc.token.spi.TokenValidationRulesRegistry;
import org.eclipse.edc.token.spi.TokenValidationService;

import com.fasterxml.jackson.databind.ObjectMapper;

import static com.nimbusds.jose.jwk.source.JWKSourceBuilder.DEFAULT_CACHE_TIME_TO_LIVE;
import static org.eclipse.edc.api.auth.delegated.DelegatedAuthenticationService.MANAGEMENT_API_CONTEXT;

 /**
  * Extension that registers an AuthenticationService that uses API Keys and register
  * an {@link ApiAuthenticationProvider} under the type called tokenbased
  */
 @Extension(value = CompositeAuthenticationExtension.NAME)
 public class CompositeAuthenticationExtension implements ServiceExtension {

    private static final String WEB_HTTP_PREFIX = "web.http";

     public static final String NAME = "Composite API Authentication";
     public static final String AUTH_KEY = "auth";

     public static final String CONFIG_ALIAS = WEB_HTTP_PREFIX + ".<context>." + AUTH_KEY + ".";

     @Setting(context = CONFIG_ALIAS, description = "All types that can be applied")
     public static final String INCLUDES_TYPES = "includes";

     public static final String COMPOSITE_TYPE = "composite";
     public static final String NONE_TYPE = "none";
     public static final String DELEGATED_TYPE = "delegated";

     @Inject
     private ApiAuthenticationProviderRegistry providerRegistry;

     @Inject
     private KeyParserRegistry keyParserRegistry;

     @Inject
     private TokenValidationService tokenValidationService;

     @Inject
     private TokenValidationRulesRegistry tokenValidationRulesRegistry;

     private final ObjectMapper objectMapper = new ObjectMapper();

     private Monitor monitor;
     private Monitor delegatedMonitor;


     @Override
     public String name() {
        return NAME;
     }

     @Override
     public void initialize(ServiceExtensionContext context) {
        monitor = context.getMonitor().withPrefix(NAME);
        delegatedMonitor = context.getMonitor().withPrefix("Delegated API Authentication");
        providerRegistry.register(COMPOSITE_TYPE, this::compositeProvider);
        providerRegistry.register(NONE_TYPE, this::noneProvider);
    }

     public Result<AuthenticationService> compositeProvider(Config config) {

        var includes = config.getString(INCLUDES_TYPES, null);
        if (includes == null || includes.isBlank()) {
            return Result.failure("Missing setting '%s%s'".formatted(CONFIG_ALIAS, INCLUDES_TYPES));
        }

        String[] compositeTypes;
        try {
            compositeTypes = objectMapper.readValue(includes.trim(), String[].class);
        } catch (Exception e) {
            return Result.failure("Setting '%s%s' must be a JSON array of authentication types, e.g. [\"tokenbased\", \"delegated\"], but was '%s': %s"
                .formatted(CONFIG_ALIAS, INCLUDES_TYPES, includes, e.getMessage()));
        }

        if (compositeTypes.length == 0) {
            return Result.failure("Setting '%s%s' does not list any authentication type".formatted(CONFIG_ALIAS, INCLUDES_TYPES));
        }

        // The JWKS-based type is served by this extension instead of the one from EDC's auth-delegated: the
        // resolver below tolerates a JWK Set whose signature and encryption key share one 'kid'.
        var overrides = Map.<String, ApiAuthenticationProvider>of(DELEGATED_TYPE, this::delegatedProvider);

        // Resolve every included type up front. An unknown type used to surface as a NullPointerException on the
        // first request, which reads like an authentication failure rather than a configuration error.
        for (var type : compositeTypes) {
            if (!overrides.containsKey(type) && providerRegistry.resolve(type) == null) {
                return Result.failure("Unknown authentication type '%s' in '%s%s' (known types: composite, none, tokenbased, delegated)"
                    .formatted(type, CONFIG_ALIAS, INCLUDES_TYPES));
            }
        }

        monitor.debug("Composite authentication configured with types %s".formatted(Arrays.toString(compositeTypes)));

        return Result.success(new CompositeAuthenticationService(compositeTypes, providerRegistry, overrides, config, monitor, objectMapper));
    }

     /**
      * Builds the delegated (JWKS-based) authentication service. Mirrors EDC's own delegated provider — same
      * settings, same {@link DelegatedAuthenticationService}, same validation rules — but resolves keys through
      * {@link SignatureJwksPublicKeyResolver}.
      */
     public Result<AuthenticationService> delegatedProvider(Config config) {
        var keyUrl = config.getString(DelegatedAuthenticationExtension.AUTH_KEY_URL, null);
        if (keyUrl == null || keyUrl.isBlank()) {
            return Result.failure("Missing setting '%s%s' required by the '%s' authentication type"
                .formatted(CONFIG_ALIAS, DelegatedAuthenticationExtension.AUTH_KEY_URL, DELEGATED_TYPE));
        }

        var cacheValidityMs = config.getLong(DelegatedAuthenticationExtension.AUTH_CACHE_VALIDITY_MS, DEFAULT_CACHE_TIME_TO_LIVE);

        if (tokenValidationRulesRegistry.getRules(MANAGEMENT_API_CONTEXT).isEmpty()) {
            delegatedMonitor.warning(("No token validation rules are registered for context '%s'. Delegated authentication "
                + "will only verify the token signature — audience and expiry are not checked.").formatted(MANAGEMENT_API_CONTEXT));
        }

        var resolver = SignatureJwksPublicKeyResolver.create(keyParserRegistry, keyUrl, delegatedMonitor, cacheValidityMs);

        return Result.success(new DelegatedAuthenticationService(resolver, delegatedMonitor, tokenValidationService, tokenValidationRulesRegistry));
    }

    public Result<AuthenticationService> noneProvider(Config config) {
        return Result.success(new NoneAuthenticationService(monitor));
    }
}
