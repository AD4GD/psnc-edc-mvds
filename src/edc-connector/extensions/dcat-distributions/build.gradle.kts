plugins {
    `java-library`
}

dependencies {
    implementation(libs.edc.spi.core)
    implementation(libs.edc.spi.asset)
    implementation(libs.edc.spi.catalog)
    implementation(libs.edc.spi.transfer)
    implementation(libs.edc.spi.jsonld)
    implementation(libs.edc.control.plane.catalog)

    testImplementation(libs.edc.junit)
    testImplementation(libs.edc.json.ld.lib)
}
