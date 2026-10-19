rootProject.name = "shared-extensions"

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
        maven {
            url = uri("https://oss.sonatype.org/content/repositories/snapshots/")
        }
        mavenCentral()
        mavenLocal()
    }
}

include("auth-composite")
include("vault-keys-seeder")
include("dcp-impl")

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
