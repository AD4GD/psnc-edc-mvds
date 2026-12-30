
plugins {
    `java-library`
}

dependencies {
    // vocabulary and constraint functions, shared with the Federated Catalog
    api(libs.psnc.policy.functions)
    implementation(libs.psnc.dataspace.trust)
    implementation(libs.edc.policy.engine.spi)  // PolicyEngine, RuleBindingRegistry, AtomicConstraintRuleFunction
    implementation(libs.edc.contract.spi)       // ContractNegotiationPolicyContext, TransferProcessPolicyContext
    implementation(libs.edc.spi.catalog)        // CatalogPolicyContext
    implementation(libs.edc.spi.policy.monitor) // PolicyMonitorContext (continuous enforcement of running transfers)
    implementation(libs.edc.spi.transfer)       // TransferProcessTerminated
    implementation(libs.edc.data.plane.spi)     // DataPlaneAccessTokenService
    implementation(libs.edc.participant.spi)    // ParticipantAgent, ParticipantAgentPolicyContext
    implementation(libs.edc.policy.spi)         // PolicyDefinitionStore, policy definition events
    implementation(libs.edc.spi.participantcontext) // ParticipantIdentityResolver
    implementation(libs.edc.validator.spi)      // JsonObjectValidatorRegistry (management API request validation)
    implementation(libs.edc.spi.asset)          // AssetIndex
    implementation(libs.edc.spi.transform)      // TypeTransformerRegistry: access policies as DSP JSON-LD for the catalog
    implementation(libs.edc.spi.jsonld)         // JsonLdKeywords

    // VC model types are provided at runtime by the DCP bundle on the connector classpath
    compileOnly(libs.edc.spi.verifiablecredentials)
    // DatasetResolverImpl, which the Federated Catalog listing reuses; part of the control plane at runtime
    compileOnly(libs.edc.control.plane.catalog)

    testImplementation(libs.edc.junit)
    testImplementation(libs.edc.spi.verifiablecredentials)
    testImplementation(libs.edc.control.plane.catalog)
    testImplementation(libs.edc.control.plane.contract) // ContractValidationServiceImpl: negotiation's access check
    testImplementation(libs.edc.lib.policy.engine)      // the real policy engine
    testImplementation(libs.snakeyaml)                  // deployment vars: FC scopes guard
    testRuntimeOnly(libs.parsson)                 // JSON-P implementation for the request validator tests
}

// Deployment tests read deployment/vars and the DCP service source; without this a cached run survives their change.
tasks.test {
    inputs.dir("${rootDir}/../../deployment/vars").withPathSensitivity(PathSensitivity.RELATIVE)
    inputs.file("${rootDir}/../shared-extensions/dcp-impl/src/main/java/org/eclipse/edc/demo/dcp/core/CallerDeclaredScopesPresentationRequestService.java")
}
