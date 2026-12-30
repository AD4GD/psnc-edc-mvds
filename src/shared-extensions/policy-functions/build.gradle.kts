plugins {
    `java-library`
    `maven-publish`
}

dependencies {
    implementation(project(":dataspace-trust"))
    api(libs.edc.spi.policy.engine)
    api(libs.edc.spi.participant)
    implementation(libs.edc.spi.contract)       // ContractNegotiationPolicyContext, TransferProcessPolicyContext
    implementation(libs.edc.spi.catalog)        // CatalogPolicyContext
    implementation(libs.edc.spi.policy.monitor) // PolicyMonitorContext
    // VC model types come at runtime from the DCP bundle of the connector and the catalog
    compileOnly(libs.edc.spi.verifiablecredentials)

    testImplementation(libs.edc.junit)
    testImplementation(libs.edc.spi.verifiablecredentials)
    testImplementation(libs.edc.lib.policy.engine)
    testImplementation(libs.junit.jupiter)
    testImplementation(libs.assertj.core)
    testImplementation(libs.mockito.core)
    // edc junit brings JUnit 6; the launcher must match it (the version comes from its junit-bom)
    testRuntimeOnly("org.junit.platform:junit-platform-launcher")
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
            artifactId = "policy-functions"
        }
    }
}
