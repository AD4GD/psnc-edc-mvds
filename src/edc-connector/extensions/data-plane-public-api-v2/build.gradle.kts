/*
 *  Copyright (c) 2022 Microsoft Corporation
 *
 *  This program and the accompanying materials are made available under the
 *  terms of the Apache License, Version 2.0 which is available at
 *  https://www.apache.org/licenses/LICENSE-2.0
 *
 *  SPDX-License-Identifier: Apache-2.0
 *
 *  Contributors:
 *       Microsoft Corporation - initial API and implementation
 *       Bayerische Motoren Werke Aktiengesellschaft (BMW AG) - improvements
 *       Mercedes-Benz Tech Innovation GmbH - publish public api context into dedicated swagger hub page
 *
 */


plugins {
    `java-library`
}

dependencies {
    api(libs.edc.http.spi)
    api(libs.edc.web.spi)
    api(libs.edc.data.plane.spi)
    api(libs.edc.data.plane.http.spi)
    implementation(libs.edc.util.lib)

    implementation(libs.edc.data.plane.util)
    implementation(libs.edc.data.plane.http)
    implementation(libs.jakarta.rsApi)
    testImplementation(libs.edc.junit)
    compileOnly("io.swagger.core.v3:swagger-annotations-jakarta:2.2.40")
}


