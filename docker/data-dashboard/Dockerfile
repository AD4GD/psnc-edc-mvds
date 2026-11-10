# Stage 1: Compile and Build angular codebase
ARG BUILDER_IMAGE
ARG BASE_IMAGE
FROM ${BUILDER_IMAGE} as build

WORKDIR /app

# Dependencies first: editing the sources must not invalidate the (network-heavy)
# npm install layer. The npm cache mount keeps downloaded tarballs between builds.
COPY src/data-dashboard/package.json src/data-dashboard/package-lock.json src/data-dashboard/.npmrc ./
RUN --mount=type=cache,target=/root/.npm \
    npm install --prefer-offline --no-audit --no-fund

COPY src/data-dashboard/ /app
RUN npm run build

# Stage 2: Serve app with nginx
FROM ${BASE_IMAGE}

COPY --from=build /app/dist/edc-demo-client /usr/share/nginx/html

EXPOSE 80

HEALTHCHECK --interval=2s --timeout=5s --retries=10 \
  CMD curl -f http://localhost/ || exit 1
