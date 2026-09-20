plugins {
    `java-library`
    `maven-publish`
}

dependencies {
    implementation(libs.edc.boot)
    api(libs.edc.spi)
    implementation(libs.edc.jwt.spi)
    // per-participant-context configuration written at onboarding (ParticipantContextConfig)
    api(libs.edc.spi.participant.context.config)
    // Nimbus is exposed on the public API (IShareTokenService.signClaims(JWTClaimsSet)),
    // so downstream modules (capabilities) compile against it.
    api(libs.nimbus.jose.jwt)
    implementation(libs.jackson.databind)

    // OkHttp client (token + PR client)
    implementation("com.squareup.okhttp3:okhttp:4.12.0")

    // OpenAPI annotations used on model classes (e.g. IShareTokenResponse)
    implementation("io.swagger.core.v3:swagger-annotations-jakarta:2.2.20")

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
            artifactId = "ishare-core"
        }
    }
}
