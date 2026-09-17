package com.psnc.mvds.ishare.parties;

import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class PartiesParserTest {

    private static final String PARTIES_INFO = """
            {
              "parties_info": {
                "total_count": 229,
                "pageCount": 1,
                "count": 2,
                "data": [
                  {
                    "party_id": "EU.EORI.PL7770002062",
                    "party_name": "PCSS Public Connector",
                    "capability_url": "https://connector.example.com/capabilities",
                    "adherence": { "status": "Active", "start_date": "2026-06-19T00:00:00.000Z" },
                    "agreements": [
                      { "type": "TermsOfUse", "status": "Accepted", "dataspace_id": "EU.DS.GND.SAGE" },
                      { "type": "AccessionAgreement", "status": "Accepted", "dataspace_id": "EU.DS.GND.SAGE" }
                    ],
                    "roles": [ { "role": "ServiceProvider" } ]
                  },
                  {
                    "party_id": "EU.EORI.NL10000001",
                    "party_name": "Test Service Consumer",
                    "capability_url": "",
                    "adherence": { "status": "NotActive" },
                    "agreements": []
                  }
                ]
              }
            }
            """;

    private final ObjectMapper mapper = new ObjectMapper();

    @Test
    void parsesPartiesTokenJwtResponse() throws Exception {
        var response = mapper.createObjectNode().put("parties_token", TestTokens.jwtWithPayload(PARTIES_INFO));

        var page = PartiesParser.parsePage(response, mapper);

        assertThat(page.totalCount()).isEqualTo(229);
        assertThat(page.parties()).hasSize(2);
        var connector = page.parties().get(0);
        assertThat(connector.partyId()).isEqualTo("EU.EORI.PL7770002062");
        assertThat(connector.partyName()).isEqualTo("PCSS Public Connector");
        assertThat(connector.capabilityUrl()).isEqualTo("https://connector.example.com/capabilities");
        assertThat(connector.adherenceStatus()).isEqualTo("Active");
        assertThat(connector.dataspaceIds()).containsExactly("EU.DS.GND.SAGE");
        assertThat(page.parties().get(1).capabilityUrl()).isEmpty();
    }

    @Test
    void parsesPlainJsonResponse() throws Exception {
        var page = PartiesParser.parsePage(mapper.readTree(PARTIES_INFO), mapper);

        assertThat(page.totalCount()).isEqualTo(229);
        assertThat(page.parties()).hasSize(2);
    }

    @Test
    void fallsBackToPageSizeWhenTotalCountMissing() throws Exception {
        var body = """
                { "parties_info": { "data": [ { "party_id": "a" }, { "party_id": "b" } ] } }
                """;
        var page = PartiesParser.parsePage(mapper.readTree(body), mapper);

        assertThat(page.totalCount()).isEqualTo(2);
        assertThat(page.parties()).extracting(IShareParty::partyId).containsExactly("a", "b");
    }

    @Test
    void returnsEmptyPageForBodyWithoutParties() throws Exception {
        var page = PartiesParser.parsePage(mapper.readTree("{}"), mapper);

        assertThat(page.parties()).isEmpty();
    }

    @Test
    void rejectsMalformedPartiesToken() {
        var response = mapper.createObjectNode().put("parties_token", "not-a-jwt");

        assertThatThrownBy(() -> PartiesParser.parsePage(response, mapper)).isInstanceOf(Exception.class);
    }

    @Test
    void matchesAppliesAdherenceAndDataspaceFilters() {
        var active = new IShareParty("id", "n", "", "Active", java.util.Set.of("EU.DS.GND.SAGE"));
        var revoked = new IShareParty("id", "n", "", "Revoked", java.util.Set.of("EU.DS.GND.SAGE"));
        var blankId = new IShareParty("", "n", "", "Active", java.util.Set.of("EU.DS.GND.SAGE"));

        assertThat(active.matches(true, "EU.DS.GND.SAGE")).isTrue();
        assertThat(active.matches(true, "")).isTrue();
        assertThat(active.matches(true, "OTHER.DS")).isFalse();
        assertThat(revoked.matches(true, "EU.DS.GND.SAGE")).isFalse();
        assertThat(revoked.matches(false, "EU.DS.GND.SAGE")).isTrue();
        assertThat(blankId.matches(true, "")).isFalse();
    }
}
