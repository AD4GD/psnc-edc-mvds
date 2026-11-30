plugins {
    `java-library`
}

dependencies {
    implementation(libs.edc.spi.core)
    implementation(libs.edc.spi.edr)
    implementation(libs.edc.spi.web)
    implementation(libs.edc.jersey.providers)
    implementation(libs.edc.spi.jsonld)
    implementation(libs.edc.spi.transform)
    implementation(libs.edc.validator.spi)
    implementation(libs.edc.spi.auth)
    implementation(libs.edc.spi.participantcontext)
    implementation(libs.jakarta.rsApi)
    implementation(libs.jakarta.annotation)

    testImplementation(libs.edc.junit)
}
