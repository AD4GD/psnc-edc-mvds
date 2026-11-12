plugins {
    `java-library`
    alias(libs.plugins.edc.build)
}

val edcBuildId = libs.plugins.edc.build.get().pluginId

allprojects {
    apply(plugin = edcBuildId)
    // edc-build adds the Sonatype snapshot repo before Maven Central; it rate-limits (429) and one 429
    // fails the whole build. Every dependency here is a release, so drop it.
    afterEvaluate {
        repositories.removeIf { it is MavenArtifactRepository && it.url.toString().contains("snapshots") }
    }
}
