plugins {
    `java-library`
}

dependencies {
    implementation(libs.edc.spi.core)
    implementation(libs.edc.spi.web)
    implementation(libs.edc.spi.jsonld)
    implementation(libs.jakarta.rsApi)
    implementation(libs.edc.spi.asset)
    implementation(libs.edc.validator.spi)

    testImplementation(libs.edc.junit)
    testImplementation(libs.edc.json.ld.lib)
}
