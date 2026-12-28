rootProject.name = "shared-extensions"

pluginManagement {
    repositories {
        mavenLocal()
        mavenCentral()
        gradlePluginPortal()
        // last: the snapshot repo rate-limits (429), and one 429 makes Gradle drop it for the whole build
        maven {
            url = uri("https://oss.sonatype.org/content/repositories/snapshots/")
        }
    }
}

dependencyResolutionManagement {

    repositories {
        mavenCentral()
        mavenLocal()
        // last: the snapshot repo rate-limits (429), and one 429 makes Gradle drop it for the whole build
        maven {
            url = uri("https://oss.sonatype.org/content/repositories/snapshots/")
        }
    }
}

include("auth-composite")
include("vault-keys-seeder")
include("dcp-impl")
include("dataspace-trust")
include("dataspace-trust-sql")
include("policy-functions")
include("jwt-revocation")

// iShare — split into modules under the "ishare/" banner directory
include("ishare-core")
include("ishare-participant-registry")
include("ishare-capabilities")
include("ishare-target-node-directory")
include("ishare-dataspace-guard")
project(":ishare-core").projectDir = file("ishare/ishare-core")
project(":ishare-participant-registry").projectDir = file("ishare/ishare-participant-registry")
project(":ishare-capabilities").projectDir = file("ishare/ishare-capabilities")
project(":ishare-target-node-directory").projectDir = file("ishare/ishare-target-node-directory")
project(":ishare-dataspace-guard").projectDir = file("ishare/ishare-dataspace-guard")
