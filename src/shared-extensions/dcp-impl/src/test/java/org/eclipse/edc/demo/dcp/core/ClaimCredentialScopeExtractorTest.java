package org.eclipse.edc.demo.dcp.core;

import org.junit.jupiter.api.Test;

import java.util.Set;

import static org.assertj.core.api.Assertions.assertThat;
import static org.eclipse.edc.policy.model.Operator.EQ;

class ClaimCredentialScopeExtractorTest {

    private final ClaimCredentialScopeExtractor extractor = new ClaimCredentialScopeExtractor();

    @Test
    void requestsTheCredentialWhoseClaimThePolicyNames() {
        assertThat(extractor.extractScopes("https://w3id.org/psnc/policy/v1/claim/PartyIdCredential/alsoKnownAs.type", EQ, "x", null))
                .isEqualTo(Set.of("org.eclipse.dspace.dcp.vc.type:PartyIdCredential:read"));
    }

    @Test
    void leavesOtherConstraintsAlone() {
        for (var operand : new Object[]{"https://w3id.org/psnc/policy/v1/purpose", "https://w3id.org/psnc/policy/v1/claim/PartyIdCredential", 1}) {
            assertThat(extractor.extractScopes(operand, EQ, "x", null)).isEmpty();
        }
    }
}
