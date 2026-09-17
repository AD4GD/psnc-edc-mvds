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
    implementation(project(":extensions:did-example-resolver"))
    implementation(project(":extensions:catalog-node-management-api"))
    implementation(libs.psnc.dcp.impl)
    implementation(libs.psnc.auth.composite)

    implementation(libs.psnc.ishare.core)
    implementation(libs.psnc.ishare.pr)
    implementation(libs.psnc.ishare.capabilities)
    // target nodes come from the iShare Participant Registry in both persistence modes, so no
    // stored directory (catalog-node-resolver / target-node-directory-sql) is on the runtime
    implementation(libs.psnc.ishare.nodes)

    // Secrets management API (SecretService is provided by connector-core/vault from the base BOM)
    runtimeOnly(libs.edc.api.secrets)

    if (project.properties.getOrDefault("persistence", "false") == "true") {
        runtimeOnly(libs.edc.bom.fc.sql) {
            // the BOM ships target-node-directory-sql, a second TargetNodeDirectory provider
            exclude(group = "org.eclipse.edc", module = "target-node-directory-sql")
        }
        runtimeOnly(libs.edc.vault.hashicorp)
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
