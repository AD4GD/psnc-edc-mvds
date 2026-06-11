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
    //implementation(project(":dist:bom:virtual-controlplane-feature-nats-bom"))

    // custom extensions
    //runtimeOnly(project(":extensions:did-example-resolver"))
    runtimeOnly(libs.psnc.dcp.impl) // some patches/impls for DCP
    //runtimeOnly(project(":extensions:data-plane-oauth2-access-token"))
    //runtimeOnly(project(":extensions:policy-engine"))
    implementation(project(":extensions:catalog-proxy"))

    // legacy data plane part
    runtimeOnly(libs.edc.bom.dataplane)

    // data plane implementation
    // data plane extension required
    //implementation(project(":extensions:signaling-auth-none"))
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

    //already in bom
    //implementation(libs.edc.data.plane.signaling.api)
    //implementation(libs.edc.data.plane.core)
    //implementation(libs.edc.control.plane.api.client)

    // previous
    runtimeOnly(libs.edc.bom.dataplane)
    implementation(project(":extensions:data-plane-public-api-v2"))

    //runtimeOnly(libs.edc.dataplane.client)
    //runtimeOnly(libs.edc.dataplane.v2)
    //runtimeOnly(libs.edc.transfer.data.plane.signaling)

    // try fix
   // implementation(libs.edc.edr.cache.api)
   // implementation(libs.edc.edr.store.core)
   // implementation(libs.edc.edr.store.receiver)

/*
    implementation(libs.edc.data.plane.signaling.api)
    implementation(libs.edc.data.plane.signaling.client)
    implementation(libs.edc.data.plane.core)
    implementation(libs.edc.data.plane.http)
    implementation(libs.edc.data.plane.iam)
    implementation(libs.edc.transfer.data.plane.signaling)
    implementation(libs.edc.control.plane.api.client)
    implementation(libs.edc.control.plane.api.configuration)
    implementation(libs.edc.configuration.filesystem)
*/


    // custom extensions
    //implementation(libs.psnc.auth.composite)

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
