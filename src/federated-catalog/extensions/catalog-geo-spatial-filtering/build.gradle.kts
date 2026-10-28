plugins {
    `java-library`
}

dependencies {
    implementation(libs.edc.core.spi)
    implementation(libs.edc.sql.lib)
    implementation(libs.edc.sql.bootstrapper)
    implementation(libs.edc.spi.transaction.datasource)
    implementation(libs.edc.fc.cache.sql)
    implementation(libs.edc.web.spi)
    implementation(libs.edc.jersey.providers)
    implementation(libs.edc.spi.jsonld)
    implementation(libs.edc.spi.transform)
    implementation(libs.jakarta.rsApi)
}
