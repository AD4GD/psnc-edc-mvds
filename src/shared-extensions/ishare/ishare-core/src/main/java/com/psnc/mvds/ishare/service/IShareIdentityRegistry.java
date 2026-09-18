package com.psnc.mvds.ishare.service;

import com.psnc.mvds.ishare.client.IShareParticipantRegistryClient;

import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.Map;
import java.util.Set;

/**
 * Per-participant-context iSHARE identities.
 *
 * <p>A virtual connector hosts several participant contexts and each is its own iSHARE party: its
 * own EORI, its own CA-signed certificate, its own did:web. iSHARE binds the party id to the
 * signing certificate (the PR checks {@code client_id} against the leaf certificate's
 * {@code serialNumber}), so one identity cannot stand in for another — hence one
 * {@link IShareTokenService} per context rather than one per runtime. Each holds its own token
 * cache, which is also what the PR expects.
 *
 * <p>The flat {@code ishare.*} settings define the <em>default</em> identity, which every lookup
 * falls back to. It exists whether or not {@code edc.participant.context.id} is set — the
 * federated catalog, for one, configures no context — so a single-tenant runtime behaves exactly
 * as it did before per-context identities existed.
 */
public class IShareIdentityRegistry {

    private final Map<String, Entry> byContext = new LinkedHashMap<>();
    private final String defaultContextId;
    private Entry defaultEntry;

    public IShareIdentityRegistry(String defaultContextId) {
        this.defaultContextId = (defaultContextId == null || defaultContextId.isBlank()) ? null : defaultContextId;
    }

    /** The identity built from the flat {@code ishare.*} settings; serves every unmatched context. */
    public void registerDefault(IShareContextIdentity identity,
                                IShareTokenService tokenService,
                                IShareParticipantRegistryClient prClient) {
        defaultEntry = new Entry(identity, tokenService, prClient);
    }

    /** An identity that belongs to exactly one participant context. */
    public void register(IShareContextIdentity identity,
                         IShareTokenService tokenService,
                         IShareParticipantRegistryClient prClient) {
        byContext.put(identity.contextId(), new Entry(identity, tokenService, prClient));
    }

    /** Identity of {@code contextId}, falling back to the default identity. */
    public IShareContextIdentity identity(String contextId) {
        var entry = resolve(contextId);
        return entry == null ? null : entry.identity();
    }

    /** Token service of {@code contextId}, falling back to the default identity's. */
    public IShareTokenService tokenService(String contextId) {
        var entry = resolve(contextId);
        return entry == null ? null : entry.tokenService();
    }

    /** PR client authenticating as {@code contextId}, falling back to the default identity's. */
    public IShareParticipantRegistryClient participantRegistryClient(String contextId) {
        var entry = resolve(contextId);
        return entry == null ? null : entry.prClient();
    }

    /** True when {@code contextId} has an identity of its own rather than inheriting the default. */
    public boolean hasOwnIdentity(String contextId) {
        return contextId != null && byContext.containsKey(contextId);
    }

    /** Every addressable context: the default one (when named) plus those configured explicitly. */
    public Set<String> contexts() {
        var all = new LinkedHashSet<String>();
        if (defaultContextId != null) {
            all.add(defaultContextId);
        }
        all.addAll(byContext.keySet());
        return all;
    }

    public String defaultContextId() {
        return defaultContextId;
    }

    public boolean isEmpty() {
        return defaultEntry == null && byContext.isEmpty();
    }

    private Entry resolve(String contextId) {
        if (contextId != null && !contextId.isBlank()) {
            var entry = byContext.get(contextId);
            if (entry != null) {
                return entry;
            }
        }
        return defaultEntry;
    }

    private record Entry(IShareContextIdentity identity,
                         IShareTokenService tokenService,
                         IShareParticipantRegistryClient prClient) {
    }
}
