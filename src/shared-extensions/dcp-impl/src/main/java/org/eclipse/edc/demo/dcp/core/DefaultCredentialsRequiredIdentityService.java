package org.eclipse.edc.demo.dcp.core;

import org.eclipse.edc.iam.decentralizedclaims.spi.scope.DcpScope;
import org.eclipse.edc.iam.decentralizedclaims.spi.scope.DcpScopeRegistry;
import org.eclipse.edc.spi.iam.ClaimToken;
import org.eclipse.edc.spi.iam.IdentityService;
import org.eclipse.edc.spi.iam.TokenParameters;
import org.eclipse.edc.spi.iam.TokenRepresentation;
import org.eclipse.edc.spi.iam.VerificationContext;
import org.eclipse.edc.spi.result.Result;

import java.util.List;
import java.util.Set;
import java.util.function.Function;
import java.util.stream.Collectors;

/**
 * Demands only the {@code default} scopes from the counter-party. EDC 0.17 refuses a request before the policy is evaluated when
 * any requested credential is missing, so an alternative ({@code or}) could not be met by its other side. What the policy names
 * is therefore asked for but not demanded, and the policy decides.
 * <p>
 * The type a caller declares itself (the catalog's) is left out even as a default: a catalog has it there for its own token.
 * {@link CallerDeclaredScopesPresentationRequestService} asks for it when the caller declares it.
 */
public class DefaultCredentialsRequiredIdentityService implements IdentityService {

    private final Function<List<String>, IdentityService> askingAlsoFor;
    private final DcpScopeRegistry scopeRegistry;

    /** {@code askingAlsoFor} gives the service that asks for these scopes too, without demanding them. */
    public DefaultCredentialsRequiredIdentityService(Function<List<String>, IdentityService> askingAlsoFor, DcpScopeRegistry scopeRegistry) {
        this.askingAlsoFor = askingAlsoFor;
        this.scopeRegistry = scopeRegistry;
    }

    @Override
    public Result<TokenRepresentation> obtainClientCredentials(String participantContextId, TokenParameters parameters) {
        return askingAlsoFor.apply(List.of()).obtainClientCredentials(participantContextId, parameters);
    }

    @Override
    public Result<ClaimToken> verifyJwtToken(String participantContextId, TokenRepresentation token, VerificationContext context) {
        var registered = scopeRegistry.getDefaultScopes();
        if (registered.failed()) {
            return Result.failure("Default scopes: " + registered.getFailureDetail());
        }
        var defaults = registered.getContent().stream().map(DcpScope::getValue).collect(Collectors.toSet());
        var requested = context.getScopes().stream()
                .filter(scope -> !CallerDeclaredScopesPresentationRequestService.isDeclarable(scope))
                .collect(Collectors.partitioningBy(defaults::contains));
        return askingAlsoFor.apply(requested.get(false)).verifyJwtToken(participantContextId, token,
                VerificationContext.Builder.newInstance().policy(context.getPolicy()).scopes(Set.copyOf(requested.get(true))).build());
    }
}
