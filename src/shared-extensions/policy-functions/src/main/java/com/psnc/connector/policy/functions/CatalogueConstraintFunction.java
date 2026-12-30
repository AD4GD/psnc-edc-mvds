package com.psnc.connector.policy.functions;

import com.psnc.connector.policy.PolicyVocabulary;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential;
import org.eclipse.edc.participant.spi.ParticipantAgentPolicyContext;
import org.eclipse.edc.policy.model.Rule;
import org.eclipse.edc.spi.monitor.Monitor;

/** Admits the catalogue service of the data space, e.g. {@code catalogue EQ "active"}. */
public class CatalogueConstraintFunction<R extends Rule, C extends ParticipantAgentPolicyContext> extends HeldCredentialConstraintFunction<R, C> {

    public CatalogueConstraintFunction(Monitor monitor, boolean logEvaluations) {
        super("catalogue", monitor, logEvaluations);
    }

    @Override
    protected boolean satisfies(VerifiableCredential credential, String rightValue, C context) {
        return isOfType(credential, PolicyVocabulary.FEDERATED_CATALOG_CREDENTIAL_TYPE);
    }
}
