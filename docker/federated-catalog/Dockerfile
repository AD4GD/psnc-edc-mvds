ARG BASE_IMAGE
FROM ${BASE_IMAGE}

# available types: dcp
ARG LAUNCHER_TYPE="dcp"
ENV LAUNCHER_TYPE=${LAUNCHER_TYPE}
ENV JAR_NAME="federated-catalog.jar"
ENV HEALTH_CHECK_PORT=8290

# Publish shared extensions + build launcher via the shared recipe (from edc-base)
COPY src/shared-extensions/ /libs/
COPY src/federated-catalog/ /app/
RUN build-edc

# Create directories and copy configurations
COPY docker/federated-catalog/config/* /app/config/
