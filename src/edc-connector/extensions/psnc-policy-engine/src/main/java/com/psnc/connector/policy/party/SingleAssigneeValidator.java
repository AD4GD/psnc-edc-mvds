package com.psnc.connector.policy.party;

import jakarta.json.JsonArray;
import jakarta.json.JsonObject;
import jakarta.json.JsonValue;
import org.eclipse.edc.validator.spi.ValidationResult;
import org.eclipse.edc.validator.spi.Validator;

import java.util.List;
import java.util.Objects;
import java.util.stream.Stream;

import static com.psnc.connector.policy.PolicyVocabulary.PARTICIPANT_KEYS;
import static org.eclipse.edc.validator.spi.Violation.violation;

/**
 * Rejects a policy definition with more than one ODRL assignee. EDC's policy model holds a single assignee and its
 * JSON-LD transformer silently keeps the first, which would narrow the policy to one participant.
 */
public class SingleAssigneeValidator implements Validator<JsonObject> {

    // the v3 API validates the expanded request, the virtual connector's v5beta API the request as sent
    private static final List<String> POLICY_KEYS = List.of("https://w3id.org/edc/v0.0.1/ns/policy", "policy", "edc:policy");
    private static final List<String> ASSIGNEE_KEYS = List.of("http://www.w3.org/ns/odrl/2/assignee", "assignee", "odrl:assignee");

    @Override
    public ValidationResult validate(JsonObject input) {
        var severalAssignees = values(input, POLICY_KEYS)
                .filter(JsonObject.class::isInstance)
                .anyMatch(policy -> values((JsonObject) policy, ASSIGNEE_KEYS).count() > 1);
        if (severalAssignees) {
            return ValidationResult.failure(violation(
                    "A policy can name one ODRL assignee only; restrict it to several participants with a '%s' isAnyOf constraint"
                            .formatted(PARTICIPANT_KEYS.get(0)), "policy.assignee"));
        }
        return ValidationResult.success();
    }

    // a property holds one value or an array of them; JSON-LD expansion always produces arrays
    private static Stream<JsonValue> values(JsonObject object, List<String> keys) {
        return keys.stream()
                .map(object::get)
                .filter(Objects::nonNull)
                .flatMap(value -> value instanceof JsonArray array ? array.stream() : Stream.of(value));
    }
}
