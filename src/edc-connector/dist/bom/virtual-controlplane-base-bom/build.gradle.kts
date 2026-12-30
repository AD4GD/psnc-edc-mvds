/*
 *  Copyright (c) 2025 Metaform Systems, Inc.
 *
 *  This program and the accompanying materials are made available under the
 *  terms of the Apache License, Version 2.0 which is available at
 *  https://www.apache.org/licenses/LICENSE-2.0
 *
 *  SPDX-License-Identifier: Apache-2.0
 *
 *  Contributors:
 *       Metaform Systems, Inc. - initial API and implementation
 *
 */

plugins {
    `java-library`
}

dependencies {
    api(project(":extensions:common:banner-extension"))
    runtimeOnly(libs.edc.core.controlplane.contract.tasks)
    runtimeOnly(libs.edc.core.controlplane.transfer.tasks)
    runtimeOnly(libs.edc.core.tasks)
    runtimeOnly(libs.edc.core.dsp.virtual)
    //runtimeOnly(libs.edc.core.dps)
    //runtimeOnly(libs.edc.core.dps.oauth)
    runtimeOnly(libs.edc.transfer.data.plane.signaling)
    runtimeOnly(libs.edc.data.plane.signaling.client)
    runtimeOnly(libs.edc.data.plane.signaling.api)
    runtimeOnly(libs.edc.control.plane.api) // the data plane reports finished and failed pushes to it

    runtimeOnly(libs.edc.edr.store.core)
    runtimeOnly(libs.edc.edr.store.receiver)

    runtimeOnly(libs.edc.callback.event.dispatcher)
    runtimeOnly(libs.edc.callback.http.dispatcher)


    runtimeOnly(libs.edc.mgmtapi.v5)
    runtimeOnly(libs.edc.core.mgmtapi.jsonschema)
    runtimeOnly(libs.edc.mgmtapi.authn.oauth2) // replaced by auth-composite extension
    runtimeOnly(libs.edc.mgmtapi.authz)
    runtimeOnly(libs.edc.core.connector)
    runtimeOnly(libs.edc.core.cel)
    runtimeOnly(libs.edc.core.runtime)
    runtimeOnly(libs.edc.core.token)
    runtimeOnly(libs.edc.core.jersey)
    runtimeOnly(libs.edc.core.jetty)
    runtimeOnly(libs.edc.core.policy.monitor)
    runtimeOnly(libs.edc.api.observability)
    runtimeOnly(libs.edc.core.controlplane)
    runtimeOnly(libs.edc.core.dataplane.selector)
    runtimeOnly(libs.edc.encryption.aes)
    runtimeOnly(libs.edc.oauth2.client)
    runtimeOnly(libs.edc.configuration.filesystem)
}

