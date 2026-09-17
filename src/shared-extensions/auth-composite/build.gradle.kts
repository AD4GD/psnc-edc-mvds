
plugins {
    `java-library`
    `maven-publish`
}

dependencies {
    implementation(libs.edc.boot)
    api(libs.edc.auth.spi)
    implementation(libs.jakarta.rsApi)

    implementation(libs.edc.auth.configuration)
    implementation(libs.edc.auth.tokenbased)
    implementation(libs.edc.auth.delegated)
    implementation(libs.edc.core.token)

    // JWKS key selection for the delegated auth type (see SignatureJwksPublicKeyResolver)
    implementation(libs.edc.keys.spi)
    implementation(libs.edc.token.spi)
    implementation(libs.nimbus.jose.jwt)

    testImplementation(libs.junit.jupiter)
    testImplementation(libs.assertj.core)
    testImplementation(libs.mockito.core)
    testImplementation(libs.okhttp.mockwebserver)
    testImplementation(libs.edc.core.token)
    testImplementation(libs.edc.keys.lib)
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
            artifactId = "auth-composite"
        }
    }
}
