package pl.psnc.edc.dataspace;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;

import static org.assertj.core.api.Assertions.assertThat;

class DataspaceDescriptionTest {

    @Test
    void readsWhatItKnows_andSurvivesARoundTrip() {
        var json = """
                {"dataspaceId": " https://ds ", "catalogRole": "", "later": 1,
                 "trustedIssuers": [{"id": "did:web:hub%3A8080:a", "supportedTypes": ["A"], "schemaUrls": {"A": "https://hub/a"}}]}""";

        var description = DataspaceDescription.parse(json).getContent();

        assertThat(description.dataspaceId()).isEqualTo("https://ds");
        assertThat(description.catalogRole()).isNull();
        assertThat(DataspaceDescription.parse(description.toJson()).getContent()).isEqualTo(description);
    }

    @ParameterizedTest
    @ValueSource(strings = {
            "null", "[]", "{", "{}",
            "{\"trustedIssuers\": [null]}",
            "{\"trustedIssuers\": [{\"id\": \"https://hub\", \"supportedTypes\": [\"A\"]}]}",
            "{\"trustedIssuers\": [{\"id\": \"did:web:hub\"}]}",
            "{\"trustedIssuers\": [{\"id\": \"did:web:hub\", \"supportedTypes\": []}]}",
            "{\"trustedIssuers\": [{\"id\": \"did:web:hub\", \"supportedTypes\": [\" \"]}]}",
            "{\"trustedIssuers\": [{\"id\": \"did:web:hub\", \"supportedTypes\": [\"*\"]}]}",
            "{\"trustedIssuers\": [{\"id\": \"did:web:hub\", \"supportedTypes\": [\"A\"], \"schemaUrls\": {\"A\": \"file:///a\"}}]}",
            "{\"trustedIssuers\": [{\"id\": \"did:web:hub\", \"supportedTypes\": [\"A\"]}, {\"id\": \"did:web:hub\", \"supportedTypes\": [\"B\"]}]}"})
    void rejectsAnIncompleteList(String json) {
        assertThat(DataspaceDescription.parse(json).failed()).isTrue();
    }
}
