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

dependencies {
    implementation(project(":extensions:did-example-resolver"))
    implementation(libs.psnc.dcp.impl)
    implementation(project(":extensions:catalog-node-management-api"))
    runtimeOnly(libs.edc.api.secrets)

    runtimeOnly(libs.bundles.connector) // base runtime
    runtimeOnly(libs.edc.api.management)
    runtimeOnly(libs.edc.api.management.config)
    runtimeOnly(libs.edc.controlplane.core) // default store impls, etc.
    runtimeOnly(libs.edc.controlplane.services) // aggregate services
    runtimeOnly(libs.edc.core.edrstore)
    runtimeOnly(libs.edc.dsp) // DSP 2025/1 protocol (was "dsp" in 0.14.0, renamed to dsp-2025 in 0.17.0)
    runtimeOnly(libs.bundles.dcp) // DCP protocol impl
    runtimeOnly(libs.edc.api.dsp.config) // json-ld expansion

    // 0.17.0: task-based executors provide DataFlowController (split from control-plane-core)
    runtimeOnly(libs.edc.core.tasks)
    runtimeOnly(libs.edc.controlplane.transfer.tasks)
    runtimeOnly(libs.edc.controlplane.contract.tasks)

    // 0.17.0: classic (single-tenant) participant context — provides SingleParticipantContextSupplier + ParticipantContextConfig
    runtimeOnly(libs.edc.participant.context.classic)

    implementation(libs.edc.configuration.filesystem)

    runtimeOnly(libs.edc.fc.core2025)
    runtimeOnly(libs.edc.fc.api)

    if (project.properties.getOrDefault("persistence", "false") == "true") {
        runtimeOnly(libs.edc.vault.hashicorp)
        runtimeOnly(libs.bundles.edc.sql.federatedcatalog)
        // 0.17.0: participant context SQL stores (needed by classic participant context in persistence mode)
        runtimeOnly(libs.edc.participantcontext.store.sql)
        runtimeOnly(libs.edc.participantcontext.config.store.sql)
    } else {
        runtimeOnly(project(":extensions:catalog-node-resolver"))
    }

    implementation(libs.psnc.auth.composite)
}

application {
    mainClass.set("org.eclipse.edc.boot.system.runtime.BaseRuntime")
}

tasks.withType<com.github.jengelman.gradle.plugins.shadow.tasks.ShadowJar> {
    exclude("**/pom.properties", "**/pom.xml")
    mergeServiceFiles()
    archiveFileName.set("federated-catalog.jar")
}

edcBuild {
    publish.set(false)
}
