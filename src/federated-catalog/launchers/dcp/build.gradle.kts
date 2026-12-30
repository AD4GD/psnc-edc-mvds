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
    runtimeOnly(libs.edc.bom.fc.base)
    runtimeOnly(libs.edc.bom.fc.dcp)

    // Custom PSNC extensions / shared libs
    implementation(project(":extensions:catalog-node-management-api"))
    // tolerant JsonObject -> Dataset; must be on the classpath in both persistence modes
    runtimeOnly(project(":extensions:catalog-distribution-hardening"))
    // compact catalogs in the query API responses
    runtimeOnly(project(":extensions:catalog-response-context"))
    implementation(libs.psnc.dcp.impl)
    runtimeOnly(libs.psnc.dataspace.trust)
    runtimeOnly(libs.psnc.jwt.revocation) // VC-JOSE-COSE Bitstring status lists
    implementation(libs.psnc.auth.composite)

    implementation(libs.psnc.ishare.core)
    implementation(libs.psnc.ishare.pr)
    implementation(libs.psnc.ishare.capabilities)
    // replaces the stored target node directory only with psnc.fc.targets.source=ishare
    implementation(libs.psnc.ishare.nodes)

    // Secrets management API (SecretService is provided by connector-core/vault from the base BOM)
    runtimeOnly(libs.edc.api.secrets)

    if (project.properties.getOrDefault("persistence", "false") == "true") {
        runtimeOnly(libs.edc.bom.fc.sql)
        runtimeOnly(libs.edc.vault.hashicorp)
        runtimeOnly(libs.psnc.dataspace.trust.sql)
        runtimeOnly(project(":extensions:catalog-geo-spatial-filtering"))
    } else {
        runtimeOnly(project(":extensions:catalog-node-resolver"))
    }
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
