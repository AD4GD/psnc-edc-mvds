rootProject.name = "edc-federated-catalog"

// this is needed to have access to snapshot builds of plugins
pluginManagement {
    repositories {
        mavenLocal()
        maven {
            url = uri("https://oss.sonatype.org/content/repositories/snapshots/")
        }
        mavenCentral()
        gradlePluginPortal()
    }
}

dependencyResolutionManagement {
    repositories {
        mavenLocal()
        maven {
            url = uri("https://oss.sonatype.org/content/repositories/snapshots/")
        }
        mavenCentral()
    }
}

include(":launchers:dcp")
include(":extensions:catalog-node-resolver")
include(":extensions:catalog-node-management-api")
include(":extensions:catalog-geo-spatial-filtering")
include(":extensions:catalog-distribution-hardening")
include(":extensions:catalog-response-context")
