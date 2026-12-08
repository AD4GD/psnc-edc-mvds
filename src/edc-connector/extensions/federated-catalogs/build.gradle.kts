plugins {
    `java-library`
}

dependencies {
    implementation(project(":extensions:participant-settings"))
    implementation(libs.edc.spi.core)
    implementation(libs.edc.spi.web)
    implementation(libs.edc.spi.auth)
    implementation(libs.edc.spi.controlplane)
    implementation(libs.edc.spi.participantcontext)
    implementation(libs.edc.spi.jsonld)
    implementation(libs.edc.spi.transform)
    implementation(libs.jakarta.rsApi)
    implementation(libs.jakarta.annotation)

    testImplementation(libs.edc.junit)
    testRuntimeOnly(libs.parsson)
}
