plugins {
    `java-library`
    `maven-publish`
}

dependencies {
    api(libs.edc.spi)
    api(libs.edc.spi.verifiablecredentials)
    implementation(libs.edc.lib.verifiablecredentials)
    implementation(libs.edc.spi.web)
    implementation(libs.edc.auth.spi)
    implementation(libs.edc.keys.spi)
    implementation(libs.edc.spi.identity.did)
    implementation(libs.edc.token.spi)
    implementation(libs.jakarta.rsApi)
    implementation(libs.jakarta.annotation)
    implementation(libs.jackson.databind)

    testImplementation(libs.junit.jupiter)
    testImplementation(libs.assertj.core)
    testImplementation(libs.mockito.core)
    testImplementation(libs.edc.token.lib)
    testImplementation(libs.nimbus.jose.jwt)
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
            artifactId = "dataspace-trust"
        }
    }
}

tasks.withType<Test> {
    useJUnitPlatform()
}
