plugins {
    `java-library`
}

dependencies {
    implementation(libs.edc.fc.spi.crawler)
    implementation(libs.edc.fc.spi)           // FccApiContexts
    implementation(libs.edc.dsp.spi.v2025)    // DATASPACE_PROTOCOL_HTTP_V_2025_1
    implementation(libs.edc.ext.jsonld)        // JsonLd + Namespaces
    implementation(libs.edc.spi.transform)     // TypeTransformerRegistry
    implementation(libs.edc.spi.catalog)       // CatalogRequestMessage, Catalog
    implementation(libs.edc.fc.core)           // PagingCatalogFetcher utilities (FederatedCatalogUtil)
    implementation(libs.jackson.databind)      // ObjectMapper
}
