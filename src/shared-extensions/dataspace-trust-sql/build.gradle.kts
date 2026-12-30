plugins {
    `java-library`
    `maven-publish`
}

dependencies {
    implementation(project(":dataspace-trust"))
    implementation(libs.jackson.databind)
    implementation(libs.edc.sql.lib)
    implementation(libs.edc.sql.bootstrapper)
    implementation(libs.edc.spi.transaction)
    implementation(libs.edc.spi.transaction.datasource)
}

group = "com.psnc.mvds"
version = "1.0.0"

publishing {
    repositories {
        mavenLocal()
    }
    publications {
        create<MavenPublication>("mavenJava") {
            from(components["java"])
            artifactId = "dataspace-trust-sql"
        }
    }
}
