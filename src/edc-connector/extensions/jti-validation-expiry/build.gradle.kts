plugins {
    `java-library`
}

dependencies {
    implementation(libs.edc.spi.core)
    implementation(libs.edc.jwt.spi)
    implementation(libs.edc.sql.lib)
    implementation(libs.edc.sql.jtivalidation)
    implementation(libs.edc.spi.transaction)
    implementation(libs.edc.spi.transaction.datasource)

    testImplementation(libs.edc.junit)
}
