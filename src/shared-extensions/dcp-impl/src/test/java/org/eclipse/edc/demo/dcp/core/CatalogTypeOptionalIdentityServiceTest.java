package org.eclipse.edc.demo.dcp.core;

import org.eclipse.edc.policy.model.Policy;
import org.eclipse.edc.spi.iam.IdentityService;
import org.eclipse.edc.spi.iam.TokenRepresentation;
import org.eclipse.edc.spi.iam.VerificationContext;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;

import java.util.Set;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;

class CatalogTypeOptionalIdentityServiceTest {

    private static final String MEMBERSHIP_SCOPE = "org.eclipse.dspace.dcp.vc.type:MembershipCredential:read";
    private static final String CATALOG_SCOPE = "org.eclipse.dspace.dcp.vc.type:FederatedCatalogCredential:read";

    private final IdentityService delegate = mock();
    private final CatalogTypeOptionalIdentityService service = new CatalogTypeOptionalIdentityService(delegate);

    @Test
    void doesNotDemandTheCatalogTypeAndKeepsTheOtherScopesAndThePolicy() {
        var policy = Policy.Builder.newInstance().build();
        var token = TokenRepresentation.Builder.newInstance().token("token").build();

        service.verifyJwtToken("catalog", token, VerificationContext.Builder.newInstance()
                .policy(policy).scopes(Set.of(MEMBERSHIP_SCOPE, CATALOG_SCOPE)).build());

        var captor = ArgumentCaptor.forClass(VerificationContext.class);
        verify(delegate).verifyJwtToken(eq("catalog"), eq(token), captor.capture());
        assertThat(captor.getValue().getScopes()).containsExactly(MEMBERSHIP_SCOPE);
        assertThat(captor.getValue().getPolicy()).isSameAs(policy);
    }
}
