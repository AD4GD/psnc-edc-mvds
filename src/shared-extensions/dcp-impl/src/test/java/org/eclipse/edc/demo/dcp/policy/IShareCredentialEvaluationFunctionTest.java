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

import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;
import static org.eclipse.edc.demo.dcp.policy.IShareCredentialEvaluationFunction.isType;

class IShareCredentialEvaluationFunctionTest {

    @Test
    void matchesBareAndExpandedTypeNames() {
        assertThat(isType("FrameworkComplianceCredential", "FrameworkComplianceCredential")).isTrue();
        assertThat(isType("https://schemas.ishare.eu/vocab#FrameworkComplianceCredential", "FrameworkComplianceCredential")).isTrue();
        assertThat(isType("https://w3id.org/mvd/credentials/MembershipCredential", "MembershipCredential")).isTrue();
    }

    @Test
    void doesNotMatchTypeNameSuffixes() {
        assertThat(isType("TrustedParticipantCredential", "ParticipantCredential")).isFalse();
        assertThat(isType("DataspaceParticipantCredential", "ParticipantCredential")).isFalse();
        assertThat(isType("PartyIdCredential", "Credential")).isFalse();
    }
}
