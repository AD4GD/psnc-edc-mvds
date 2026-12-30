plugins {
    `java-library`
}

dependencies {
    implementation(libs.edc.spi)
    implementation(libs.edc.spi.web)
    implementation(libs.jakarta.rsApi)
    implementation(libs.jakarta.json.api)

    testImplementation("org.mockito:mockito-core:5.14.0")
    testImplementation("org.assertj:assertj-core:3.26.3")
    testImplementation("org.junit.jupiter:junit-jupiter-api:5.11.3")
    testRuntimeOnly("org.junit.jupiter:junit-jupiter-engine:5.11.3")
    testRuntimeOnly(libs.parsson)
}
