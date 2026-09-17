plugins {
    `java-library`
    `maven-publish`
}

dependencies {
    implementation(project(":ishare-core"))

    implementation(libs.edc.boot)
    api(libs.edc.spi)
    implementation(libs.edc.spi.catalog)        // CatalogPolicyContext
    implementation(libs.edc.spi.contract)       // ContractNegotiationPolicyContext, TransferProcessPolicyContext
    implementation(libs.edc.spi.policy.engine)  // PolicyEngine, PolicyValidatorRule
    implementation(libs.edc.spi.participant)    // ParticipantAgentPolicyContext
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
            artifactId = "ishare-dataspace-guard"
        }
    }
}
