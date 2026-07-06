
plugins {
    `java-library`
}

dependencies {
    implementation(libs.edc.contract.spi)
    implementation(libs.edc.policy.engine.spi)
    implementation(libs.edc.participant.spi)
    //implementation(libs.edc.jsonld.spi)
    implementation(libs.edc.json.ld)
    implementation(libs.edc.connector.core)

    // DCP: reuse the shared MVD credential-evaluation helper (AbstractCredentialEvaluationFunction,
    // MVD_NAMESPACE, getCredentialList) plus the VC SPI model types (VerifiableCredential / CredentialSubject).
    // compileOnly: both are already on the connector runtime classpath (dcp-impl via the launcher, and the VC
    // SPI via the DCP bundle), so we only need them to compile against.
    compileOnly(libs.psnc.dcp.impl)
    compileOnly(libs.edc.spi.verifiablecredentials)
}
