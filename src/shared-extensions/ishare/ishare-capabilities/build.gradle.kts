plugins {
    `java-library`
    `maven-publish`
}

dependencies {
    implementation(project(":ishare-core"))

    implementation(libs.edc.boot)
    api(libs.edc.spi)
    implementation(libs.jakarta.rsApi)
    implementation(libs.edc.http)
    implementation(libs.edc.spi.web) // PortMappingRegistry for the dedicated web context
    implementation(libs.nimbus.jose.jwt) // JWTClaimsSet
    implementation(libs.jackson.databind)

    // OpenAPI annotations for API documentation
    implementation("io.swagger.core.v3:swagger-annotations-jakarta:2.2.20")

    testImplementation(libs.junit.jupiter)
    testImplementation(libs.assertj.core)
    testImplementation("com.squareup.okhttp3:okhttp:4.12.0")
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
            artifactId = "ishare-capabilities"
        }
    }
}
