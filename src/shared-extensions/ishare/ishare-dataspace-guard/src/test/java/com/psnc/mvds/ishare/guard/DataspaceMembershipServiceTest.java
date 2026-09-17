package com.psnc.mvds.ishare.guard;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.psnc.mvds.ishare.capabilities.CapabilitiesFeatureResolver;
import com.psnc.mvds.ishare.did.DidResolver;
import com.psnc.mvds.ishare.parties.IShareParty;
import com.psnc.mvds.ishare.parties.PartiesFetcher;
import okhttp3.OkHttpClient;
import org.eclipse.edc.spi.monitor.Monitor;
import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.Optional;
import java.util.Set;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anySet;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class DataspaceMembershipServiceTest {

    private static final String DATASPACE = "EU.DS.GND.SAGE";
    private static final String MEMBER_DID = "did:web:member-ih%3A7093:bob";

    private final ObjectMapper mapper = new ObjectMapper();
    private final Monitor monitor = new Monitor() {
    };
    private final PartiesFetcher partiesFetcher = mock(PartiesFetcher.class);
    private final CapabilitiesFeatureResolver resolver = mock(CapabilitiesFeatureResolver.class);

    private DataspaceMembershipService service(Set<String> staticAllowed) {
        var didResolver = new DidResolver(resolver, new OkHttpClient(), mapper, monitor, Set.of("identity-hub-did"));
        return new DataspaceMembershipService(partiesFetcher, didResolver, monitor,
                DATASPACE, true, staticAllowed);
    }

    private JsonNode capabilitiesInfo(String json) {
        try {
            return mapper.readTree(json);
        } catch (Exception e) {
            throw new RuntimeException(e);
        }
    }

    private static IShareParty party(String id, String capabilityUrl, String adherence, String dataspaceId) {
        return new IShareParty(id, id, capabilityUrl, adherence, Set.of(dataspaceId));
    }

    @Test
    void membershipByPartyIdAndResolvedDid() {
        when(partiesFetcher.fetchAll()).thenReturn(List.of(
                party("EU.EORI.PL1", "https://one.example.com/capabilities", "Active", DATASPACE),
                party("EU.EORI.PL2", "", "Active", DATASPACE),
                party("EU.EORI.NL9", "https://foreign.example.com/capabilities", "Active", "OTHER.DS")));
        // PL1 publishes its DID as a participant_did capabilities claim
        when(resolver.fetchCapabilitiesInfo(eq("https://one.example.com/capabilities")))
                .thenReturn(Optional.of(capabilitiesInfo("{\"participant_did\":\"" + MEMBER_DID + "\"}")));

        var service = service(Set.of());
        service.refresh();

        assertThat(service.isLoaded()).isTrue();
        assertThat(service.isMember("EU.EORI.PL1")).isTrue();       // by party id
        assertThat(service.isMember(MEMBER_DID)).isTrue();          // by DID from participant_did claim
        assertThat(service.isMember("EU.EORI.PL2")).isTrue();       // member without capability url — still a member by id
        assertThat(service.isMember("EU.EORI.NL9")).isFalse();      // other dataspace
        assertThat(service.isMember("did:web:unknown")).isFalse();
    }

    @Test
    void notLoadedAndEmptyBeforeFirstRefresh() {
        var service = service(Set.of());

        assertThat(service.isLoaded()).isFalse();
        assertThat(service.isMember("EU.EORI.PL1")).isFalse();
    }

    @Test
    void staticAllowlistWorksWithoutRefresh() {
        var service = service(Set.of("did:web:fc-ih%3A7103:piotr"));

        assertThat(service.isMember("did:web:fc-ih%3A7103:piotr")).isTrue();
    }

    @Test
    void failedRefreshKeepsLastKnownSet() {
        when(partiesFetcher.fetchAll())
                .thenReturn(List.of(party("EU.EORI.PL1", "", "Active", DATASPACE)))
                .thenThrow(new IllegalStateException("PR unreachable"));

        var service = service(Set.of());
        service.refresh();
        service.refresh(); // fails

        assertThat(service.isLoaded()).isTrue();
        assertThat(service.isMember("EU.EORI.PL1")).isTrue();
    }

    @Test
    void unresolvableDidDoesNotBreakRefresh() {
        when(partiesFetcher.fetchAll()).thenReturn(List.of(
                party("EU.EORI.PL1", "https://one.example.com/capabilities", "Active", DATASPACE)));
        // no participant_did claim and no resolvable did-document feature → DID stays unresolved
        when(resolver.fetchCapabilitiesInfo(anyString()))
                .thenReturn(Optional.of(capabilitiesInfo("{\"party_id\":\"EU.EORI.PL1\"}")));
        when(resolver.findFeatureUrl(any(), anySet())).thenReturn(Optional.empty());

        var service = service(Set.of());
        service.refresh();

        assertThat(service.isLoaded()).isTrue();
        assertThat(service.isMember("EU.EORI.PL1")).isTrue(); // still member by party id
    }
}
