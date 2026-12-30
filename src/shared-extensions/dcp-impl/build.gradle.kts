
plugins {
    `java-library`
    `maven-publish`
}

dependencies {
    implementation(project(":dataspace-trust"))
    implementation(libs.edc.dcp.core)
    implementation(libs.edc.dcp.lib)
    implementation(libs.edc.dcp.service)
    implementation(libs.edc.spi.identity.trust)
    implementation(libs.nimbus.jose.jwt)
    implementation(libs.edc.spi.transform)
    implementation(libs.edc.spi.catalog)
    implementation(libs.edc.spi.contract)       // ContractRequestMessage
    implementation(libs.edc.spi.transfer)       // TransferRequestMessage
    implementation(libs.edc.spi.identity.did)
    implementation(libs.edc.lib.jws2020)
    implementation(libs.edc.lib.transform)
    implementation(libs.edc.spi.verifiablecredentials)
    implementation(libs.edc.lib.verifiablecredentials)
    implementation(libs.edc.token.spi)
    implementation(libs.edc.spi.participant.context.config)
    implementation(libs.edc.spi)

    testImplementation(libs.junit.jupiter)
    testImplementation(libs.assertj.core)
    testImplementation(libs.mockito.core)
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
            artifactId = "dcp-impl"
        }
    }
}

tasks.withType<Test> {
    useJUnitPlatform()
}
