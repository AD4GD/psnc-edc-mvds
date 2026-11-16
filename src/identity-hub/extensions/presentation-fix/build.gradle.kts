plugins {
    `java-library`
}

dependencies {
    implementation(libs.edc.ih.spi.credentials)
    implementation(libs.edc.token.spi)
    implementation(libs.edc.token.lib)
    implementation(libs.edc.jwt.spi)
    implementation(libs.edc.spi)
}
