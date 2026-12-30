
rootProject.name = "edc-identity-hub-virtual"

pluginManagement {
    repositories {
        mavenCentral()
        gradlePluginPortal()
        maven {
            url = uri("https://oss.sonatype.org/content/repositories/snapshots/")
        }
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

include("launchers:dcp")
include("extensions:superuser-seed")
include("extensions:presentation-fix")
include("extensions:rejected-request-filter")
include("extensions:did-also-known-as")
