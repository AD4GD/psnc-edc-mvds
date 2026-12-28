package org.eclipse.edc.demo.dcp.core;

import org.eclipse.edc.spi.iam.ClaimToken;
import org.eclipse.edc.spi.iam.IdentityService;
import org.eclipse.edc.spi.iam.TokenParameters;
import org.eclipse.edc.spi.iam.TokenRepresentation;
import org.eclipse.edc.spi.iam.VerificationContext;
import org.eclipse.edc.spi.result.Result;

import java.util.stream.Collectors;

/**
 * Never demands a caller-declared type (the catalog's credential) from the counter-party. EDC 0.17 uses the {@code default}
 * scopes both for the own token and for what is required of others, so a catalog that declares its type would refuse every
 * participant without one. {@link CallerDeclaredScopesPresentationRequestService} still asks for it when the caller declares it.
 */
public class CatalogTypeOptionalIdentityService implements IdentityService {

    private final IdentityService delegate;

    public CatalogTypeOptionalIdentityService(IdentityService delegate) {
        this.delegate = delegate;
    }

    @Override
    public Result<TokenRepresentation> obtainClientCredentials(String participantContextId, TokenParameters parameters) {
        return delegate.obtainClientCredentials(participantContextId, parameters);
    }

    @Override
    public Result<ClaimToken> verifyJwtToken(String participantContextId, TokenRepresentation token, VerificationContext context) {
        var required = context.getScopes().stream()
                .filter(scope -> !CallerDeclaredScopesPresentationRequestService.isDeclarable(scope))
                .collect(Collectors.toSet());
        return delegate.verifyJwtToken(participantContextId, token,
                VerificationContext.Builder.newInstance().policy(context.getPolicy()).scopes(required).build());
    }
}
