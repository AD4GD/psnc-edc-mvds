plugins {
    `java-library`
}

dependencies {
    implementation(libs.edc.spi.core)
    implementation(libs.edc.sql.lib)
    implementation(libs.edc.sql.assetindex)
    implementation(libs.edc.sql.policydef)
    implementation(libs.edc.sql.contractdef)
    implementation(libs.edc.sql.contractneg)
    implementation(libs.edc.sql.transferprocess)
    implementation(libs.edc.spi.sql.lease)
    implementation(libs.edc.sql.lease)
    implementation(libs.edc.spi.transaction)
    implementation(libs.edc.spi.transaction.datasource)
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
    testImplementation(libs.edc.query.lib)
    testImplementation(libs.jersey.server)
    testImplementation(libs.jersey.hk2)
}
