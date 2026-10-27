package com.psnc.connector.policy.party;

import jakarta.json.Json;
import jakarta.json.JsonObject;
import jakarta.json.JsonValue;
import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;

class SingleAssigneeValidatorTest {

    private static final String EDC_POLICY = "https://w3id.org/edc/v0.0.1/ns/policy";
    private static final String ODRL_ASSIGNEE = "http://www.w3.org/ns/odrl/2/assignee";

    private final SingleAssigneeValidator validator = new SingleAssigneeValidator();

    @Test
    void expandedRequest() {
        assertThat(validator.validate(expanded()).succeeded()).isTrue();
        assertThat(validator.validate(expanded("did:web:a.example")).succeeded()).isTrue();
        assertThat(validator.validate(expanded("did:web:a.example", "did:web:b.example")).failed()).isTrue();
    }

    @Test
    void compactedRequest() {
        assertThat(validator.validate(compacted(Json.createValue("did:web:a.example"))).succeeded()).isTrue();
        assertThat(validator.validate(compacted(Json.createArrayBuilder().add("did:web:a.example").build())).succeeded()).isTrue();

        var result = validator.validate(compacted(Json.createArrayBuilder().add("did:web:a.example").add("did:web:b.example").build()));

        assertThat(result.failed()).isTrue();
        assertThat(result.getFailureMessages()).singleElement().asString().contains("participant");
    }

    private static JsonObject expanded(String... assignees) {
        var policy = Json.createObjectBuilder();
        if (assignees.length > 0) {
            var ids = Json.createArrayBuilder();
            for (var assignee : assignees) {
                ids.add(Json.createObjectBuilder().add("@id", assignee));
            }
            policy.add(ODRL_ASSIGNEE, ids);
        }
        return Json.createObjectBuilder().add(EDC_POLICY, Json.createArrayBuilder().add(policy)).build();
    }

    private static JsonObject compacted(JsonValue assignee) {
        return Json.createObjectBuilder()
                .add("@type", "PolicyDefinition")
                .add("policy", Json.createObjectBuilder().add("@type", "Set").add("assignee", assignee))
                .build();
    }
}
