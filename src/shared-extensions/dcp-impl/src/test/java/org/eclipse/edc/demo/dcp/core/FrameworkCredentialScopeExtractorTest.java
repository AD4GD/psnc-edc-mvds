package org.eclipse.edc.demo.dcp.core;

import org.eclipse.edc.connector.controlplane.contract.spi.types.agreement.ContractAgreementMessage;
import org.eclipse.edc.connector.controlplane.contract.spi.types.negotiation.ContractRequestMessage;
import org.eclipse.edc.connector.controlplane.transfer.spi.types.protocol.TransferRequestMessage;
import org.eclipse.edc.policy.context.request.spi.RequestPolicyContext;
import org.eclipse.edc.spi.iam.RequestContext;
import org.eclipse.edc.spi.types.domain.message.RemoteMessage;
import org.junit.jupiter.api.Test;

import java.util.Set;

import static org.assertj.core.api.Assertions.assertThat;
import static org.eclipse.edc.policy.model.Operator.EQ;
import static org.eclipse.edc.policy.model.Operator.IS_ANY_OF;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class FrameworkCredentialScopeExtractorTest {

    private static final String PSNC = "https://w3id.org/psnc/policy/v1/";
    private static final String AUTHORIZATION_SCOPE = "org.eclipse.dspace.dcp.vc.type:AccessAuthorizationCredential:read";

    private final FrameworkCredentialScopeExtractor extractor = new FrameworkCredentialScopeExtractor();

    @Test
    void asksForTheCredentialsBehindTheConstraints() {
        assertThat(extractor.extractScopes(PSNC + "authorization", EQ, "active", null)).containsExactly(AUTHORIZATION_SCOPE);
        assertThat(extractor.extractScopes(PSNC + "attribute", IS_ANY_OF, "First, Second", null)).isEqualTo(Set.of(
                "org.eclipse.dspace.dcp.vc.type:First:read", "org.eclipse.dspace.dcp.vc.type:Second:read"));
        assertThat(extractor.extractScopes(PSNC + "country", EQ, "PL", null)).isEmpty();
    }

    @Test
    void onlyTheProviderAsks_whenItEvaluatesThePolicy() {
        var atTheProvider = new ConsumerCredentialScopeExtractor(extractor);

        assertThat(atTheProvider.extractScopes(PSNC + "authorization", EQ, "active", with(mock(ContractRequestMessage.class)))).containsExactly(AUTHORIZATION_SCOPE);
        assertThat(atTheProvider.extractScopes(PSNC + "authorization", EQ, "active", with(mock(TransferRequestMessage.class)))).containsExactly(AUTHORIZATION_SCOPE);
        assertThat(atTheProvider.extractScopes(PSNC + "authorization", EQ, "active", with(mock(ContractAgreementMessage.class)))).isEmpty();
    }

    private static RequestPolicyContext with(RemoteMessage message) {
        var request = mock(RequestContext.class);
        when(request.getMessage()).thenReturn(message);
        var context = mock(RequestPolicyContext.class);
        when(context.requestContext()).thenReturn(request);
        return context;
    }
}
