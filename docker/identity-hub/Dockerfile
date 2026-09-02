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
RUN build-edc

RUN mkdir -p /app/certs
COPY docker/identity-hub/config/* /app/config/
COPY docker/identity-hub/certs/* /app/certs/
