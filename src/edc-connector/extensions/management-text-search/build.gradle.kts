plugins {
    `java-library`
}

dependencies {
    implementation(libs.edc.spi.core)
    implementation(libs.edc.sql.lib)
    implementation(libs.edc.sql.assetindex)
    implementation(libs.edc.sql.policydef)
    implementation(libs.edc.sql.contractdef)

    testImplementation(libs.edc.junit)
    testImplementation(libs.edc.query.lib)
}
