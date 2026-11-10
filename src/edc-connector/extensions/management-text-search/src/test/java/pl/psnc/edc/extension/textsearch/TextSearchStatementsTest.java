package pl.psnc.edc.extension.textsearch;

import org.eclipse.edc.spi.query.Criterion;
import org.eclipse.edc.spi.query.QuerySpec;
import org.eclipse.edc.spi.query.SortOrder;
import org.eclipse.edc.sql.lease.spi.LeaseStatements;
import org.junit.jupiter.api.Test;

import java.time.Clock;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.Mockito.mock;

class TextSearchStatementsTest {

    private static final Criterion OWN_CONTEXT = new Criterion("participantContextId", "=", "ctx");

    @Test
    void asset_searchIsAnExtraClauseAfterTheStockCriteria() {
        var statement = new TextSearchAssetStatements().createQuery(query(OWN_CONTEXT, search(" baltic ")));

        assertThat(statement.getQueryAsString())
                .startsWith("SELECT * FROM edc_asset AS a WHERE participant_context_id = ? AND (asset_id ILIKE ? ESCAPE '\\'")
                .contains("jsonb_path_query(properties::jsonb, 'lax $.* ? (@.type() == \"string\")')")
                .contains("jsonb_path_query(properties::jsonb, 'lax $.**.\"@value\" ? (@.type() == \"string\")')")
                .endsWith("LIMIT ? OFFSET ?;");
        assertThat(statement.getParameters()).containsExactly("ctx", "%baltic%", "%baltic%", 20, 40);
    }

    @Test
    void asset_withoutSearch_isTheStockQuery() {
        var statement = new TextSearchAssetStatements().createQuery(query(OWN_CONTEXT));

        assertThat(statement.getQueryAsString()).doesNotContain("ILIKE");
        assertThat(statement.getParameters()).containsExactly("ctx", 20, 40);
    }

    @Test
    void policy_searchesIdNameAssigneeAndConstraintOperands() {
        var statement = new TextSearchPolicyStatements().createQuery(query(search("research")));

        assertThat(statement.getQueryAsString())
                .contains("(policy_id ILIKE ? ESCAPE '\\' OR assignee ILIKE ? ESCAPE '\\'")
                .contains("jsonb_build_array(permissions::jsonb, prohibitions::jsonb, duties::jsonb), 'lax $.**.value")
                .contains("jsonb_path_query(private_properties::jsonb, 'lax $.\"https://w3id.org/edc/v0.0.1/ns/name\".**");
        assertThat(statement.getParameters()).containsExactly("%research%", "%research%", "%research%", "%research%", 20, 40);
    }

    @Test
    void contractDefinition_searchesIdsAndAssetSelectorValues() {
        var statement = new TextSearchContractDefinitionStatements().createQuery(query(OWN_CONTEXT, search("asset-1")));

        assertThat(statement.getQueryAsString())
                .contains("(contract_definition_id ILIKE ? ESCAPE '\\' OR access_policy_id ILIKE ? ESCAPE '\\' OR contract_policy_id ILIKE ?")
                .contains("jsonb_path_query(assets_selector::jsonb, 'lax $[*].operandRight[*]");
        assertThat(statement.getParameters()).containsExactly("ctx", "%asset-1%", "%asset-1%", "%asset-1%", "%asset-1%", 20, 40);
    }

    @Test
    void contractAgreement_searchesIdAssetAndBothParties_newestFirst() {
        var statements = new TextSearchContractNegotiationStatements(mock(LeaseStatements.class), Clock.systemUTC());
        var querySpec = QuerySpec.Builder.newInstance()
                .filter(List.of(OWN_CONTEXT, search("provider")))
                .sortField("contractSigningDate").sortOrder(SortOrder.DESC)
                .offset(40).limit(20)
                .build();

        var statement = statements.createAgreementsQuery(querySpec);

        assertThat(statement.getQueryAsString())
                .startsWith("SELECT * FROM edc_contract_agreement")
                .contains("(agr_id ILIKE ? ESCAPE '\\' OR asset_id ILIKE ? ESCAPE '\\' OR provider_agent_id ILIKE ? ESCAPE '\\' OR consumer_agent_id ILIKE ?")
                .contains("ORDER BY signing_date DESC");
        assertThat(statement.getParameters()).containsExactly("ctx", "%provider%", "%provider%", "%provider%", "%provider%", 20, 40);
    }

    @Test
    void transferProcess_searchesIdAssetContractAndCorrelationId() {
        var statements = new TextSearchTransferProcessStatements(mock(LeaseStatements.class), Clock.systemUTC());
        var querySpec = QuerySpec.Builder.newInstance()
                .filter(List.of(OWN_CONTEXT, search("asset-1")))
                .sortField("createdAt").sortOrder(SortOrder.DESC)
                .offset(40).limit(21)
                .build();

        var statement = statements.createQuery(querySpec);

        assertThat(statement.getQueryAsString())
                .startsWith("SELECT * FROM edc_transfer_process")
                .contains("(transferprocess_id ILIKE ? ESCAPE '\\' OR asset_id ILIKE ? ESCAPE '\\' OR contract_id ILIKE ? ESCAPE '\\' OR correlation_id ILIKE ?")
                .contains("ORDER BY created_at DESC");
        assertThat(statement.getParameters()).containsExactly("ctx", "%asset-1%", "%asset-1%", "%asset-1%", "%asset-1%", 21, 40);
    }

    @Test
    void split_keepsPagingAndSortingAndEscapesWildcards() {
        var querySpec = QuerySpec.Builder.newInstance()
                .filter(List.of(OWN_CONTEXT, search("50%_off\\")))
                .offset(10).limit(5).sortField("id").sortOrder(SortOrder.DESC)
                .build();

        var split = TextSearch.split(querySpec);

        assertThat(split.patterns()).containsExactly("%50\\%\\_off\\\\%");
        assertThat(split.query().getFilterExpression()).containsExactly(OWN_CONTEXT);
        assertThat(split.query().getOffset()).isEqualTo(10);
        assertThat(split.query().getLimit()).isEqualTo(5);
        assertThat(split.query().getSortField()).isEqualTo("id");
        assertThat(split.query().getSortOrder()).isEqualTo(SortOrder.DESC);
    }

    @Test
    void split_rejectsBlankText() {
        assertThatThrownBy(() -> TextSearch.split(query(search(" ")))).isInstanceOf(IllegalArgumentException.class);
    }

    private static Criterion search(String text) {
        return new Criterion("id", TextSearch.OPERATOR, text);
    }

    private static QuerySpec query(Criterion... criteria) {
        return QuerySpec.Builder.newInstance().filter(List.of(criteria)).offset(40).limit(20).build();
    }
}
