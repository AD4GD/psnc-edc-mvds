/*
*  Copyright (c) 2023 Bayerische Motoren Werke Aktiengesellschaft (BMW AG)
*
*  This program and the accompanying materials are made available under the
*  terms of the Apache License, Version 2.0 which is available at
*  https://www.apache.org/licenses/LICENSE-2.0
*
*  SPDX-License-Identifier: Apache-2.0
*
*  Contributors:
*       Bayerische Motoren Werke Aktiengesellschaft (BMW AG) - Initial API and Implementation
*
*/

plugins {
    `java-library`
    id("application")
    alias(libs.plugins.shadow)
}

// This runtime drives negotiations and transfers through the task executors
// (control-plane-{contract,transfer}-task-executor + tasks-store-poll-executor). The classic
// state machines ship in these two artifacts, which control-plane-core still pulls in; leaving
// them on the classpath runs both engines over the same entity, producing duplicate DSP messages,
// duplicate contract agreements, and "currently leased" / 409 failures against the counterparty.
// Excluded configuration-wide because control-plane-core is reachable through several BOM paths.
configurations.all {
    exclude(group = "org.eclipse.edc", module = "control-plane-contract-manager")
    exclude(group = "org.eclipse.edc", module = "control-plane-transfer-manager")
}

dependencies {
    // virtual control plane part
    implementation(project(":dist:bom:virtual-controlplane-base-bom"))
    implementation(project(":dist:bom:virtual-controlplane-memory-bom"))
    implementation(project(":dist:bom:virtual-controlplane-feature-dcp-bom"))

    // custom extensions
    runtimeOnly(libs.psnc.dcp.impl) // some patches/impls for DCP
    runtimeOnly(libs.psnc.dataspace.trust)
    runtimeOnly(libs.psnc.jwt.revocation) // VC-JOSE-COSE Bitstring status lists
    //implementation(libs.psnc.auth.composite)
    runtimeOnly(project(":extensions:data-plane-oauth2-access-token"))
    runtimeOnly(project(":extensions:psnc-policy-engine"))
    implementation(project(":extensions:federated-catalog-criteria"))
    runtimeOnly(project(":extensions:federated-catalogs"))
    runtimeOnly(project(":extensions:participant-settings"))
    runtimeOnly(project(":extensions:asset-write"))
    runtimeOnly(project(":extensions:dcat-distributions"))
    runtimeOnly(project(":extensions:management-edr-api"))

    // iShare participant registry integration
    implementation(libs.psnc.ishare.core)
    implementation(libs.psnc.ishare.pr)
    implementation(libs.psnc.ishare.capabilities)
    implementation(libs.psnc.ishare.guard)

    // legacy data plane part
    implementation(project(":extensions:data-plane-public-api-v2"))

    runtimeOnly(libs.edc.bom.dataplane)

    // data plane implementation
    implementation(libs.edc.boot)
    implementation(libs.edc.core.runtime)
    implementation(libs.edc.ext.http)
    implementation(libs.edc.spi.token)
    implementation(libs.edc.lib.token)
    implementation(libs.edc.lib.crypto)
    implementation(libs.edc.lib.keys)
    
    // key seed
    runtimeOnly(libs.tink)
    implementation(libs.nimbus.jwt)

    // the single-participant context and DSP; the management API is v5beta only (v3 ignores the tenant)
    implementation(libs.edc.participant.context.connector.classic.core)
    implementation(libs.edc.dsp.single)

    // seeds the default participant-context config into the persistent store so DCP token
    // validation finds it (no-op when the classic in-memory bridge is the active store)
    runtimeOnly(project(":extensions:participant-context-config-seed"))

    if (project.properties.getOrDefault("persistence", "false") == "true") {
        // virtual connector — per-context SQL stores
        implementation(project(":dist:bom:virtual-controlplane-feature-sql-bom"))
        runtimeOnly(libs.bundles.edc.sql.data.plane)
        runtimeOnly(libs.edc.vault.hashicorp)
        runtimeOnly(libs.psnc.dataspace.trust.sql)
        // text:contains search for the management API's asset, policy and contract definition queries
        runtimeOnly(project(":extensions:management-text-search"))
        // EDC 0.17 never deletes the JTI validation entries
        runtimeOnly(project(":extensions:jti-validation-expiry"))
    }
}

tasks.withType<com.github.jengelman.gradle.plugins.shadow.tasks.ShadowJar> {
    exclude("**/pom.properties", "**/pom.xml")
    mergeServiceFiles()
    archiveFileName.set("connector.jar")
}

application {
    mainClass.set("org.eclipse.edc.boot.system.runtime.BaseRuntime")
}

edcBuild {
    publish.set(false)
}
