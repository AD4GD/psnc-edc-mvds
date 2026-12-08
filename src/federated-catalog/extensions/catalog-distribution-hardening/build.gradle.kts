plugins {
    `java-library`
}

dependencies {
    implementation(libs.edc.core.spi)
    implementation(libs.edc.spi.jsonld)
    implementation(libs.edc.spi.transform)
    implementation(libs.edc.spi.catalog)
    implementation(libs.edc.spi.participant)
    implementation(libs.edc.fc.core.v2025)
    implementation(libs.psnc.policy.functions)  // ACCESS_POLICIES_PROPERTY

    testImplementation(libs.edc.lib.transform)
    testImplementation(libs.edc.lib.json)
}
