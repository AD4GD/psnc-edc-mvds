package com.psnc.mvds.ishare.directory;

import com.psnc.mvds.ishare.capabilities.CapabilitiesFeatureResolver;
import com.psnc.mvds.ishare.did.DidResolver;
import com.psnc.mvds.ishare.parties.IShareParty;
import com.psnc.mvds.ishare.parties.PartiesFetcher;
import org.eclipse.edc.crawler.spi.TargetNode;
import org.eclipse.edc.spi.monitor.Monitor;
import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.Optional;
import java.util.Set;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.anySet;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class ISharePartiesNodeDirectoryTest {

    private static final String DATASPACE = "EU.DS.GND.SAGE";
    private static final String OWN_ID = "EU.EORI.PL0000000000";
    private static final Set<String> DSP_IDS = Set.of("connector-dsp", "dsp");

    private final Monitor monitor = new Monitor() {
    };
    private final PartiesFetcher partiesFetcher = mock(PartiesFetcher.class);
    private final CapabilitiesFeatureResolver resolver = mock(CapabilitiesFeatureResolver.class);
    private final DidResolver didResolver = mock(DidResolver.class);

private ISharePartiesNodeDirectory directory(long refreshSeconds) {
    return new ISharePartiesNodeDirectory(partiesFetcher, resolver, didResolver, DSP_IDS, monitor,
            OWN_ID, refreshSeconds, List.of("dataspace-protocol-http:2025-1"));
}

private static IShareParty party(String id, String name, String capabilityUrl, String adherence, String dataspaceId) {
    return new IShareParty(id, name, capabilityUrl, adherence, Set.of(dataspaceId));
}

@Test
void resolvesEligiblePartiesToTargetNodes() {
    when(partiesFetcher.fetchAll()).thenReturn(List.of(
            party("EU.EORI.PL1", "Provider One", "https://one.example.com/capabilities", "Active", DATASPACE),
            party(OWN_ID, "Myself", "https://self.example.com/capabilities", "Active", DATASPACE),
            party("EU.EORI.PL2", "Inactive Party", "https://two.example.com/capabilities", "Revoked", DATASPACE),
            party("EU.EORI.PL3", "Other Dataspace", "https://three.example.com/capabilities", "Active", "OTHER.DS"),
            party("EU.EORI.PL4", "No Capability", "", "Active", DATASPACE)));
    // PL1 exposes the connector-dsp feature and a resolvable DID → produces a target node.
    when(resolver.resolveFeatureUrl(eq("https://one.example.com/capabilities"), anySet()))
            .thenReturn(Optional.of("https://one.example.com/api/dsp"));
    when(didResolver.resolveDid("https://one.example.com/capabilities"))
            .thenReturn(Optional.of("did:web:one-ih:provider"));
    // PL2 and PL3 are returned by the PR (server-side filters ran there); they reach the
    // resolver here but expose no connector-dsp feature → no target node.
    when(resolver.resolveFeatureUrl(eq("https://two.example.com/capabilities"), anySet()))
            .thenReturn(Optional.empty());
    when(resolver.resolveFeatureUrl(eq("https://three.example.com/capabilities"), anySet()))
            .thenReturn(Optional.empty());

    var nodes = directory(60).getAll();

    assertThat(nodes).hasSize(1);
    var node = nodes.get(0);
    // the node id is the DCP did:web, NOT the iSHARE EORI — the DSP token audience must match it
    assertThat(node.id()).isEqualTo("did:web:one-ih:provider");
    assertThat(node.name()).isEqualTo("Provider One");
    assertThat(node.targetUrl()).isEqualTo("https://one.example.com/api/dsp");
    assertThat(node.supportedProtocols()).containsExactly("dataspace-protocol-http:2025-1");
    // self (OWN_ID) and PL4 (blank capability URL) are skipped before the resolver;
    // PL1, PL2, PL3 all reach the resolver.
    verify(resolver, times(3)).resolveFeatureUrl(anyString(), anySet());
}

@Test
void doesNotClientSideFilterAdherenceOrDataspace() {
    // A party the PR returned without an adherence block / with another dataspace id still flows
    // through to capability resolution — the PR is the sole source of truth for those filters.
    when(partiesFetcher.fetchAll()).thenReturn(List.of(
            party("EU.EORI.PL9", "Unfiltered", "https://nine.example.com/capabilities", "", "")));
    when(resolver.resolveFeatureUrl(anyString(), anySet()))
            .thenReturn(Optional.of("https://nine.example.com/api/dsp"));
    when(didResolver.resolveDid("https://nine.example.com/capabilities"))
            .thenReturn(Optional.of("did:web:nine-ih:party"));

    var nodes = directory(60).getAll();

    assertThat(nodes).hasSize(1);
    assertThat(nodes.get(0).id()).isEqualTo("did:web:nine-ih:party");
    verify(resolver, times(1)).resolveFeatureUrl(anyString(), anySet());
}

    @Test
    void skipsPartiesWithoutDspFeature() {
        when(partiesFetcher.fetchAll()).thenReturn(List.of(
                party("EU.EORI.PL1", "Portal", "https://portal.example.com/capabilities", "Active", DATASPACE)));
        when(resolver.resolveFeatureUrl(anyString(), anySet())).thenReturn(Optional.empty());

        assertThat(directory(60).getAll()).isEmpty();
    }

    @Test
    void skipsPartiesWithDspButNoResolvableDid() {
        // has a DSP endpoint but no did:web resolvable from capabilities → cannot complete a DCP
        // handshake, so it must not become a crawl target (would only produce repeated 401s).
        when(partiesFetcher.fetchAll()).thenReturn(List.of(
                party("EU.EORI.PL1", "Provider One", "https://one.example.com/capabilities", "Active", DATASPACE)));
        when(resolver.resolveFeatureUrl(anyString(), anySet())).thenReturn(Optional.of("https://one.example.com/api/dsp"));
        when(didResolver.resolveDid(anyString())).thenReturn(Optional.empty());

        assertThat(directory(60).getAll()).isEmpty();
    }

    @Test
    void cachesNodesWithinRefreshInterval() {
        when(partiesFetcher.fetchAll()).thenReturn(List.of(
                party("EU.EORI.PL1", "One", "https://one.example.com/capabilities", "Active", DATASPACE)));
        when(resolver.resolveFeatureUrl(anyString(), anySet())).thenReturn(Optional.of("https://one.example.com/api/dsp"));
        when(didResolver.resolveDid(anyString())).thenReturn(Optional.of("did:web:one-ih:party"));

        var directory = directory(3600);
        directory.getAll();
        directory.getAll();

        verify(partiesFetcher, times(1)).fetchAll();
    }

    @Test
    void keepsLastKnownNodesWhenRefreshFails() {
        when(partiesFetcher.fetchAll())
                .thenReturn(List.of(party("EU.EORI.PL1", "One", "https://one.example.com/capabilities", "Active", DATASPACE)))
                .thenThrow(new IllegalStateException("PR unreachable"));
        when(resolver.resolveFeatureUrl(anyString(), anySet())).thenReturn(Optional.of("https://one.example.com/api/dsp"));
        when(didResolver.resolveDid(anyString())).thenReturn(Optional.of("did:web:one-ih:party"));

        var directory = directory(0); // no caching: every getAll() refreshes
        var first = directory.getAll();
        var second = directory.getAll();

        assertThat(first).hasSize(1);
        assertThat(second).isEqualTo(first);
    }

    @Test
    void insertAndRemoveAreNoOps() {
        var directory = directory(60);
        directory.insert(new TargetNode("n", "id", "url", List.of("dataspace-protocol-http:2025-1")));

        assertThat(directory.remove("id")).isNull();
    }
}
