ARG BUILDER_IMAGE
ARG BASE_IMAGE
FROM ${BUILDER_IMAGE} AS build

# The site renders the Markdown in ptf/spec, which it expects at ../spec.
WORKDIR /app/site

COPY ptf/site/package.json ptf/site/package-lock.json ./
RUN --mount=type=cache,target=/root/.npm \
    npm ci --prefer-offline --no-audit --no-fund

COPY ptf/spec /app/spec
COPY ptf/site /app/site

# Canonical URL written into the pages and the sitemap.
ARG PTF_SITE_URL=https://trust-framework-dcp-data-space.apps.bst2.paas.psnc.pl
RUN PTF_SITE_URL=${PTF_SITE_URL} npm run build

# Runtime stage (static hosting)
FROM ${BASE_IMAGE}
COPY docker/ptf-site/nginx.conf /etc/nginx/nginx.conf
COPY --from=build /app/site/build /usr/share/nginx/html
EXPOSE 8080
