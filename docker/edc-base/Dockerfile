ARG BASE_IMAGE=bellsoft/liberica-openjdk-debian:17
FROM ${BASE_IMAGE}

ARG HARICA_CERT_URL="https://repo.harica.gr/certs/HARICA-TLS-Root-2021-RSA.pem"
ARG HARICA_CERT_ALIAS="harica-tls-root-2021-rsa"

# gradle build-time settings inherited by every derived service build
ENV ORG_GRADLE_PROJECT_persistence=true
ENV JVM_ARGS=""

# Port serving /api/check/health - differs per service (and per deployment profile of the
# same service), so each derived Dockerfile overrides this with its own default, and compose
# can override it again per-instance via the container environment.
ENV HEALTH_CHECK_PORT=8080

# Install required tools
RUN apt update \
    && apt install -y curl unzip \
    && apt clean \
    && rm -rf /var/cache/apt/archives /var/lib/apt/lists

# Add HARICA CA to JVM truststore for TLS connections to partners using HARICA-issued certs.
RUN curl -fsSL -o /tmp/harica.pem "$HARICA_CERT_URL" \
    && keytool -importcert \
        -noprompt \
        -cacerts \
        -alias "$HARICA_CERT_ALIAS" \
        -storepass changeit \
        -file /tmp/harica.pem \
    && rm -f /tmp/harica.pem

# Shared EDC build recipe
COPY build-edc /usr/local/bin/build-edc
RUN chmod +x /usr/local/bin/build-edc

HEALTHCHECK --interval=5s --timeout=5s --retries=10 CMD curl --fail http://localhost:$HEALTH_CHECK_PORT/api/check/health

ENTRYPOINT [ "sh", "-c", "exec java $JVM_ARGS -jar /app/app.jar" ]
