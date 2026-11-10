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
RUN --mount=type=cache,target=/root/.gradle --mount=type=cache,target=/root/.m2 build-edc

# Create directories and copy configurations
COPY docker/federated-catalog/config/* /app/config/
