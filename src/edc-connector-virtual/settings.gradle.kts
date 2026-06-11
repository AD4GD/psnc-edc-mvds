
rootProject.name = "edc-connector"

pluginManagement {
    repositories {
        mavenCentral()
        gradlePluginPortal()
    }
}

dependencyResolutionManagement {
    repositories {
        mavenCentral()
        mavenLocal()
    }
}

include("launchers:virtual")
include("extensions:did-example-resolver")

include("extensions:policy-engine")
include("extensions:data-plane-oauth2-access-token")
include("extensions:catalog-proxy")
include("extensions:did-example-resolver")

// virtual connector — multi-tenant participant context modules (EDC >= 0.17.0)
include(":extensions:control-plane:tasks:listener:tasks-store-poll-executor")
include(":extensions:common:banner-extension")
include(":extensions:signaling-auth-none")

include(":extensions:data-plane-public-api-v2")

// BOM modules ----------------------------------------------------------------
include(":dist:bom:virtual-controlplane-base-bom")
include(":dist:bom:virtual-controlplane-memory-bom")
include(":dist:bom:virtual-controlplane-feature-dcp-bom")
include(":dist:bom:virtual-controlplane-feature-sql-bom")
include(":dist:bom:virtual-controlplane-feature-nats-bom")

