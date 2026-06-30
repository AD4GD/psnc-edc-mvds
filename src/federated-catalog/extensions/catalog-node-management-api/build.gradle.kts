plugins {
    `java-library`
}

dependencies {
    implementation(libs.edc.fc.spi.crawler)
    implementation(libs.edc.web.spi)

    implementation("jakarta.ws.rs:jakarta.ws.rs-api:3.1.0")
}
