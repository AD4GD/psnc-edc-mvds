#
#    Merged Keycloak image (Data Space Hub + iSHARE Onboarding Portal).
#
#    Single Keycloak instance hosting a shared "Organizations" realm used by
#    both the Data Space Hub services and the iSHARE Onboarding Portal.
#
#    Custom SPI providers (from the Onboarding Portal):
#      - portal-link-authenticated-user  (Authenticator)
#      - eherkenning-claim-sync          (EventListener)
#      - proposal-email-provider         (RealmResourceProvider / REST)
#
#    The legacy sovity "dat-extension" (IDS DAT mapper) and the DAPS realm
#    have been removed.
#

ARG KC_VERSION=26.7.3

# ---- Stage 1: build the Onboarding Portal Keycloak SPI provider jar ----
FROM maven:3-eclipse-temurin-17 AS provider-builder
ARG KC_VERSION
WORKDIR /home/obp-provider
COPY ./keycloak/providers/obp/ ./
# -D overrides the provider pom's pinned keycloak.version, so it tracks KC_VERSION
RUN mvn -D "keycloak.version=${KC_VERSION}" clean package

# ---- Stage 2: prepare Keycloak with providers, theme and realm import ----
FROM quay.io/keycloak/keycloak:${KC_VERSION} AS builder

ENV KC_FEATURES=scripts,preview \
    KC_DB=postgres

# custom SPI providers
COPY --from=provider-builder /home/obp-provider/target/proposal-email-provider-*.jar /opt/keycloak/providers/

# themes (custom + sovity)
COPY ./keycloak/themes/ /opt/keycloak/themes/

# entrypoint with post-start bootstrap (eHerkenning broker flow, event listener, client sync)
COPY --chmod=0555 ./keycloak/entrypoint.sh /usr/local/bin/kc-entrypoint.sh

# pre-augment the keycloak image (providers/themes registered)
RUN /opt/keycloak/bin/kc.sh build

# ---- Stage 3: runtime ----
FROM quay.io/keycloak/keycloak:${KC_VERSION}

ENV KC_FEATURES=scripts,preview \
    KC_DB=postgres

COPY --from=builder /opt/keycloak/ /opt/keycloak/
COPY --from=builder /usr/local/bin/kc-entrypoint.sh /usr/local/bin/kc-entrypoint.sh

# realm templates: the entrypoint picks one via KC_REALM_PROFILE
# (dataspace | participant), expands ${VAR} tokens from the environment and
# writes the result into data/import for `start --import-realm`.
COPY ./keycloak/realm/onboarding-realm.json /opt/keycloak/data/import-templates/onboarding-realm.json
COPY ./keycloak/realm/participant-realm.json /opt/keycloak/data/import-templates/participant-realm.json

USER root
RUN mkdir -p /opt/keycloak/data/import && \
    chmod -R a+rX /opt/keycloak/data/import-templates && \
    chmod -R a+rwX /opt/keycloak/data/import
USER 1000

ENTRYPOINT ["/usr/local/bin/kc-entrypoint.sh"]
