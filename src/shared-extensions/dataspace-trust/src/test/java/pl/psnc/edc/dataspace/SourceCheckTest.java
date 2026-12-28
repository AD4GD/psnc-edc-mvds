package pl.psnc.edc.dataspace;

import org.eclipse.edc.spi.result.Result;
import org.junit.jupiter.api.Test;

import java.time.Clock;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.mock;

class SourceCheckTest {

    private static final String SOURCE = "https://dsh.example";

    private final DataspaceTrust trust = new DataspaceTrust(null, null, new InMemoryDataspaceDescriptionStore(), Clock.systemUTC());
    private Result<DataspaceDescription> published;
    private final SourceCheck check = new SourceCheck(trust, url -> published, Clock.systemUTC(), mock());

    @Test
    void comparesWithTheSource_ignoringOrder() {
        var imported = description(SOURCE, "A", "B");
        trust.update(imported);
        assertThat(check.outcomeFor(imported)).isNull();

        assertThat(stateWhen(Result.success(description(SOURCE, "B", "A")))).isEqualTo(SourceCheck.State.SAME);
        assertThat(stateWhen(Result.success(description(SOURCE, "A")))).isEqualTo(SourceCheck.State.CHANGED);
        assertThat(stateWhen(Result.failure("down"))).isEqualTo(SourceCheck.State.UNREACHABLE);
        assertThat(trust.runtime()).contains(imported);

        var next = description(SOURCE, "A");
        assertThat(check.outcomeFor(next)).as("an outcome of an earlier import").isNull();
    }

    @Test
    void leavesAListEnteredByHandAlone() {
        trust.update(description(null, "A"));

        check.run();

        assertThat(check.outcomeFor(trust.runtime().orElseThrow())).isNull();
    }

    private SourceCheck.State stateWhen(Result<DataspaceDescription> answer) {
        published = answer;
        check.run();
        return check.outcomeFor(trust.runtime().orElseThrow()).state();
    }

    private static DataspaceDescription description(String source, String... types) {
        return new DataspaceDescription("https://ds", null, List.of(new TrustedIssuer("did:web:hub", List.of(types))), source);
    }
}
