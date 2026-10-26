
plugins {
    `java-library`
}

dependencies {
    implementation(libs.edc.policy.engine.spi)  // PolicyEngine, RuleBindingRegistry, AtomicConstraintRuleFunction
    implementation(libs.edc.contract.spi)       // ContractNegotiationPolicyContext, TransferProcessPolicyContext
    implementation(libs.edc.spi.catalog)        // CatalogPolicyContext
    implementation(libs.edc.spi.policy.monitor) // PolicyMonitorContext (continuous enforcement of running transfers)
    implementation(libs.edc.participant.spi)    // ParticipantAgent, ParticipantAgentPolicyContext
    implementation(libs.edc.policy.spi)         // PolicyDefinitionStore, policy definition events
    implementation(libs.edc.spi.participantcontext) // ParticipantIdentityResolver
    implementation(libs.edc.validator.spi)      // JsonObjectValidatorRegistry (management API request validation)

    // VC model types are provided at runtime by the DCP bundle on the connector classpath
    compileOnly(libs.edc.spi.verifiablecredentials)

    testImplementation(libs.edc.junit)
    testImplementation(libs.edc.spi.verifiablecredentials)
    testRuntimeOnly(libs.parsson)                 // JSON-P implementation for the request validator tests
}
