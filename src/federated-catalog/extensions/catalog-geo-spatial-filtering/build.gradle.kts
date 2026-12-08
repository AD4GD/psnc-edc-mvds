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
    implementation(libs.psnc.policy.functions)  // ACCESS_POLICIES_PROPERTY
    // the catalog's DSP endpoint: CatalogProtocolService, token validation, access policy evaluation
    implementation(libs.edc.fc.spi)
    implementation(libs.edc.spi.catalog)
    implementation(libs.edc.spi.control.plane)
    implementation(libs.edc.spi.request.policy.context)
    implementation(libs.edc.spi.policy.engine)
    implementation(libs.edc.spi.participant)
    implementation(libs.edc.spi.participant.context)
}
