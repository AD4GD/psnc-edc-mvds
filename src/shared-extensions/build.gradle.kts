plugins {
    java
    `maven-publish`
}

group = "com.psnc.mvds"
version = "1.0.0"

subprojects {
    apply(plugin = "java-library")
    apply(plugin = "maven-publish")

    repositories {
        mavenLocal()
        mavenCentral()
        // last: the snapshot repo rate-limits (429), and one 429 makes Gradle drop it for the whole build
        maven {
            url = uri("https://oss.sonatype.org/content/repositories/snapshots/")
        }
    }
}
