package com.psnc.mvds.ishare.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import okhttp3.OkHttpClient;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.security.Vault;

/**
 * Builds a {@link IShareTokenService} for one party, holding the collaborators every identity
 * shares (PR URL, vault, HTTP client). Lets identities be created after boot, when a participant
 * context is onboarded at runtime.
 */
public class IShareTokenServiceFactory {

    private final String participantRegistryUrl;
    private final Vault vault;
    private final Monitor monitor;
    private final OkHttpClient httpClient;
    private final ObjectMapper objectMapper;

    public IShareTokenServiceFactory(String participantRegistryUrl, Vault vault, Monitor monitor,
                                     OkHttpClient httpClient, ObjectMapper objectMapper) {
        this.participantRegistryUrl = participantRegistryUrl;
        this.vault = vault;
        this.monitor = monitor;
        this.httpClient = httpClient;
        this.objectMapper = objectMapper;
    }

    /**
     * If only one of {@code prIss}/{@code prAud} is given the other mirrors it; if neither is given
     * both fall back to the party's client id.
     */
    public IShareTokenService create(String clientId, String prIss, String prAud,
                                     String vaultKeySecret, String vaultCertSecret) {
        if (isBlank(prIss) && isBlank(prAud)) {
            prIss = clientId;
            prAud = clientId;
        } else if (isBlank(prIss)) {
            prIss = prAud;
        } else if (isBlank(prAud)) {
            prAud = prIss;
        }
        return new IShareTokenService(participantRegistryUrl, clientId, prIss, prAud,
                vaultKeySecret, vaultCertSecret, vault, monitor, httpClient, objectMapper);
    }

    public String participantRegistryUrl() {
        return participantRegistryUrl;
    }

    public Monitor monitor() {
        return monitor;
    }

    public OkHttpClient httpClient() {
        return httpClient;
    }

    public ObjectMapper objectMapper() {
        return objectMapper;
    }

    private static boolean isBlank(String value) {
        return value == null || value.isBlank();
    }
}
