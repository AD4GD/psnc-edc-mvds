ARG BASE_IMAGE
FROM ${BASE_IMAGE}

# available types: dcp
ARG LAUNCHER_TYPE="dcp"
ENV LAUNCHER_TYPE=${LAUNCHER_TYPE}
ENV JAR_NAME="identity-hub.jar"
# Default health check port (consumer profile); provider/fc/virtual instances override via compose
ENV HEALTH_CHECK_PORT=7080

COPY src/shared-extensions/ /libs/
COPY src/identity-hub/ /app/
RUN --mount=type=cache,target=/root/.gradle --mount=type=cache,target=/root/.m2 build-edc

COPY docker/identity-hub/config/* /app/config/
