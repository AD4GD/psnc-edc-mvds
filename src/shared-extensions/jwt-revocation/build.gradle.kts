plugins {
    `java-library`
    `maven-publish`
}

dependencies {
    implementation(libs.edc.spi.verifiablecredentials)
    implementation(libs.edc.spi.identity.did)
    implementation(libs.edc.spi)
    implementation(libs.edc.token.spi)
    implementation(libs.edc.http.spi)
    implementation(libs.edc.util.lib)
    implementation(libs.jakarta.rsApi)
    implementation(libs.okhttp)
    implementation(libs.jackson.databind)

    testImplementation(libs.junit.jupiter)
    testImplementation(libs.assertj.core)
    testImplementation(libs.mockito.core)
    testImplementation(libs.jackson.datatype.jsr310)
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
            artifactId = "jwt-revocation"
        }
    }
}

tasks.withType<Test> {
    useJUnitPlatform()
}
