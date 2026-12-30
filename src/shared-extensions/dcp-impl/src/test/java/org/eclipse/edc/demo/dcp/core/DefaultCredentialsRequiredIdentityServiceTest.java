package org.eclipse.edc.demo.dcp.core;

import org.eclipse.edc.iam.decentralizedclaims.spi.scope.DcpScope;
import org.eclipse.edc.iam.decentralizedclaims.spi.scope.DcpScopeRegistry;
import org.eclipse.edc.policy.model.Policy;
import org.eclipse.edc.spi.iam.IdentityService;
import org.eclipse.edc.spi.iam.TokenRepresentation;
import org.eclipse.edc.spi.iam.VerificationContext;
import org.eclipse.edc.spi.result.ServiceResult;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;

import java.util.ArrayList;
import java.util.List;
import java.util.Set;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

class DefaultCredentialsRequiredIdentityServiceTest {

    private static final String MEMBERSHIP_SCOPE = "org.eclipse.dspace.dcp.vc.type:MembershipCredential:read";
    private static final String CATALOG_SCOPE = "org.eclipse.dspace.dcp.vc.type:FederatedCatalogCredential:read";
    private static final String AUTHORIZATION_SCOPE = "org.eclipse.dspace.dcp.vc.type:AccessAuthorizationCredential:read";

    private final IdentityService delegate = mock();
    private final DcpScopeRegistry registry = mock();
    private final List<String> askedAlso = new ArrayList<>();
    private final TokenRepresentation token = TokenRepresentation.Builder.newInstance().token("token").build();
    private final Policy policy = Policy.Builder.newInstance().build();
    private final DefaultCredentialsRequiredIdentityService service = new DefaultCredentialsRequiredIdentityService(scopes -> {
        askedAlso.addAll(scopes);
        return delegate;
    }, registry);

    @Test
    void demandsTheDefaults_asksForWhatThePolicyNames_andLeavesOutTheCatalogType() {
        when(registry.getDefaultScopes()).thenReturn(ServiceResult.success(List.of(scope(MEMBERSHIP_SCOPE), scope(CATALOG_SCOPE))));

        service.verifyJwtToken("participant", token, context(MEMBERSHIP_SCOPE, CATALOG_SCOPE, AUTHORIZATION_SCOPE));

        var captor = ArgumentCaptor.forClass(VerificationContext.class);
        verify(delegate).verifyJwtToken(eq("participant"), eq(token), captor.capture());
        assertThat(captor.getValue().getScopes()).containsExactly(MEMBERSHIP_SCOPE);
        assertThat(captor.getValue().getPolicy()).isSameAs(policy);
        assertThat(askedAlso).containsExactly(AUTHORIZATION_SCOPE);
    }

    @Test
    void refusesWhenTheDefaultsAreUnknown() {
        when(registry.getDefaultScopes()).thenReturn(ServiceResult.unexpected("no database"));

        assertThat(service.verifyJwtToken("participant", token, context(MEMBERSHIP_SCOPE)).failed()).isTrue();
        verifyNoInteractions(delegate);
    }

    private VerificationContext context(String... scopes) {
        return VerificationContext.Builder.newInstance().policy(policy).scopes(Set.of(scopes)).build();
    }

    private static DcpScope scope(String value) {
        return DcpScope.Builder.newInstance().id(value).value(value).build();
    }
}
