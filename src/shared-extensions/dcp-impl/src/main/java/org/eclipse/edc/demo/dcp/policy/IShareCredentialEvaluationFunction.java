/*
 *  Copyright (c) 2026 PSNC
 *
 *  This program and the accompanying materials are made available under the
 *  terms of the Apache License, Version 2.0 which is available at
 *  https://www.apache.org/licenses/LICENSE-2.0
 *
 *  SPDX-License-Identifier: Apache-2.0
 */

package org.eclipse.edc.demo.dcp.policy;

import org.eclipse.edc.participant.spi.ParticipantAgentPolicyContext;
import org.eclipse.edc.policy.engine.spi.AtomicConstraintRuleFunction;
import org.eclipse.edc.policy.model.Operator;
import org.eclipse.edc.policy.model.Permission;

public class IShareCredentialEvaluationFunction<C extends ParticipantAgentPolicyContext> extends AbstractCredentialEvaluationFunction implements AtomicConstraintRuleFunction<Permission, C> {
    public static final String ISHARE_CONSTRAINT_KEY = "iSHARE.credential";

    private IShareCredentialEvaluationFunction() {
    }

    public static <C extends ParticipantAgentPolicyContext> IShareCredentialEvaluationFunction<C> create() {
        return new IShareCredentialEvaluationFunction<>() {
        };
    }

    @Override
    public boolean evaluate(Operator operator, Object rightOperand, Permission permission, C policyContext) {
        if (!operator.equals(Operator.EQ)) {
            policyContext.reportProblem("Invalid operator '%s', only accepts '%s'".formatted(operator, Operator.EQ));
            return false;
        }
        if (!(rightOperand instanceof String credentialType) || credentialType.isBlank()) {
            policyContext.reportProblem("Right-operand must be an iSHARE credential type");
            return false;
        }

        var participantAgent = policyContext.participantAgent();
        if (participantAgent == null) {
            policyContext.reportProblem("No ParticipantAgent found on context.");
            return false;
        }

        var credentials = getCredentialList(participantAgent);
        if (credentials.failed()) {
            policyContext.reportProblem(credentials.getFailureDetail());
            return false;
        }

        return credentials.getContent().stream()
                .anyMatch(vc -> vc.getType().stream().anyMatch(type -> isType(type, credentialType)));
    }

    // a JSON-LD credential may carry the expanded type IRI instead of the bare name
    static boolean isType(String type, String expected) {
        return type.equals(expected) || type.endsWith("#" + expected) || type.endsWith("/" + expected);
    }
}
