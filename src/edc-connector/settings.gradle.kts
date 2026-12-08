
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

include("extensions:psnc-policy-engine")
include("extensions:data-plane-oauth2-access-token")
include("extensions:federated-catalog-criteria")
include("extensions:federated-catalogs")
include("extensions:participant-settings")
include("extensions:participant-context-config-seed")
include("extensions:management-text-search")
include("extensions:asset-write")
include("extensions:dcat-distributions")
include("extensions:jti-validation-expiry")
include("extensions:management-edr-api")

// virtual connector — multi-tenant participant context modules (EDC >= 0.17.0)
include(":extensions:control-plane:tasks:listener:tasks-store-poll-executor")
include(":extensions:common:banner-extension")

include(":extensions:data-plane-public-api-v2")

// BOM modules ----------------------------------------------------------------
include(":dist:bom:virtual-controlplane-base-bom")
include(":dist:bom:virtual-controlplane-memory-bom")
include(":dist:bom:virtual-controlplane-feature-dcp-bom")
include(":dist:bom:virtual-controlplane-feature-sql-bom")
