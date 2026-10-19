plugins {
    `java-library`
    `maven-publish`
}

dependencies {
    implementation(project(":ishare-core"))

    implementation(libs.edc.boot)
    api(libs.edc.spi)
    api(libs.edc.fc.spi.crawler) // TargetNodeDirectory / TargetNode / TargetNodeFilter
    implementation(libs.jackson.databind)
    implementation(libs.okhttp)

    testImplementation(libs.junit.jupiter)
    testImplementation(libs.assertj.core)
    testImplementation(libs.mockito.core)
    testImplementation(libs.okhttp.mockwebserver)
}

tasks.withType<Test> {
    useJUnitPlatform()
}

group = "com.psnc.mvds"
version = "1.0.0"

publishing {
    repositories {
        mavenLocal()
    }
    publications {
        create<MavenPublication>("mavenJava") {
            from(components["java"])
            artifactId = "ishare-target-node-directory"
        }
    }
}
