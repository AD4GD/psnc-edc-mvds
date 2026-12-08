plugins {
    `java-library`
}

dependencies {
    api(libs.edc.spi.core)
    implementation(libs.edc.spi.web)
    implementation(libs.edc.spi.auth)
    implementation(libs.edc.spi.participantcontext)
    implementation(libs.edc.spi.participantcontext.config)
    implementation(libs.edc.spi.transaction)
    implementation(libs.jakarta.rsApi)
    implementation(libs.jakarta.annotation)

    testImplementation(libs.edc.junit)
    testRuntimeOnly(libs.parsson)
}
