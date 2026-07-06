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
    // virtual control plane part
    implementation(project(":dist:bom:virtual-controlplane-base-bom"))
    implementation(project(":dist:bom:virtual-controlplane-memory-bom"))
    implementation(project(":dist:bom:virtual-controlplane-feature-dcp-bom"))

    // custom extensions
    runtimeOnly(libs.psnc.dcp.impl) // some patches/impls for DCP
    //implementation(libs.psnc.auth.composite)
    runtimeOnly(project(":extensions:did-example-resolver"))
    runtimeOnly(project(":extensions:data-plane-oauth2-access-token"))
    runtimeOnly(project(":extensions:psnc-policy-engine"))
    implementation(project(":extensions:catalog-proxy"))

    // legacy data plane part
    implementation(project(":extensions:data-plane-public-api-v2"))

    runtimeOnly(libs.edc.bom.dataplane)

    // data plane implementation
    implementation(libs.edc.boot)
    implementation(libs.edc.core.runtime)
    implementation(libs.edc.ext.http)
    implementation(libs.dataplane.sdk)
    implementation(libs.edc.spi.token)
    implementation(libs.edc.lib.token)
    implementation(libs.edc.lib.crypto)
    implementation(libs.edc.lib.keys)
    
    // key seed
    runtimeOnly(libs.tink)
    implementation(libs.nimbus.jwt)

    // include single participant management api and persistence
    implementation(libs.edc.mgmtapi.v3)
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
