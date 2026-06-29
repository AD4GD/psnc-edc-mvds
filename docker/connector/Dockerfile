ARG BASE_IMAGE
FROM ${BASE_IMAGE}

# available types: virtual
ARG LAUNCHER_TYPE="virtual"
ARG JVM_ARGS=""
ARG HARICA_CERT_URL="https://repo.harica.gr/certs/HARICA-TLS-Root-2021-RSA.pem"
ARG HARICA_CERT_ALIAS="harica-tls-root-2021-rsa"

ENV PROJECT_PATH="src/edc-connector"
ENV SHARED_EXTENSIONS_PATH="src/shared-extensions-v0.18.0-snapshot"

ENV ORG_GRADLE_PROJECT_persistence=true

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

WORKDIR /app

# Create gradlew caching layer
COPY $PROJECT_PATH/gradlew /app/
COPY $PROJECT_PATH/gradle /app/gradle
RUN chmod +x /app/gradlew
# Cache gradlew wrapper download
RUN ./gradlew --version

# Publish local maven packages (temporarily disabled)
WORKDIR /libs
COPY $SHARED_EXTENSIONS_PATH/ /libs/
RUN chmod +x /libs/gradlew
RUN ./gradlew publishToMavenLocal --no-daemon

WORKDIR /app

# Copy the remaining source code
COPY $PROJECT_PATH/ /app/

RUN chmod +x /app/gradlew

# Build the project
RUN ./gradlew launchers:$LAUNCHER_TYPE:build --no-daemon

# Define the path to the built JAR
ENV APP_BUILD_PATH=/app/launchers/$LAUNCHER_TYPE/build/libs/connector.jar

# Copy the built JAR
RUN cp $APP_BUILD_PATH /app/app.jar

# Create directories and copy configurations
COPY ./docker/connector/config/* /app/config/

# HEALTHCHECK requires testing health of the container itself, not the routed name, so it must use localhost (local network of the container).
HEALTHCHECK --interval=5s --timeout=5s --retries=10 --start-period=30s CMD \
    CFG="${EDC_FS_CONFIG:-/app/configuration.properties}"; \
    PORT="${WEB_HTTP_PORT:-$(sed -n "s/^web\.http\.port[[:space:]]*=[[:space:]]*\([0-9]\{1,\}\).*/\1/p" "$CFG" 2>/dev/null | head -1)}"; \
    BASE="${WEB_HTTP_PATH:-$(sed -n "s/^web\.http\.path[[:space:]]*=[[:space:]]*\([^[:space:]]\{1,\}\).*/\1/p" "$CFG" 2>/dev/null | head -1)}"; \
    curl --fail "http://localhost:${PORT:-8080}${BASE:-/api}/check/health"

# Define the entrypoint
ENV JVM_ARGS=$JVM_ARGS
ENTRYPOINT [ "sh", "-c", \
    "exec java $JVM_ARGS -jar /app/app.jar" ]
