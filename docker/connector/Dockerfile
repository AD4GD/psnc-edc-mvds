ARG BASE_IMAGE
FROM ${BASE_IMAGE}

# available types: virtual
ARG LAUNCHER_TYPE="virtual"
ENV LAUNCHER_TYPE=${LAUNCHER_TYPE}
ENV JAR_NAME="connector.jar"
# Default health check port (consumer profile); provider/virtual instances override via compose
ENV HEALTH_CHECK_PORT=8080

COPY src/shared-extensions/ /libs/
COPY src/edc-connector/ /app/
RUN --mount=type=cache,target=/root/.gradle --mount=type=cache,target=/root/.m2 build-edc

COPY docker/connector/config/* /app/config/
