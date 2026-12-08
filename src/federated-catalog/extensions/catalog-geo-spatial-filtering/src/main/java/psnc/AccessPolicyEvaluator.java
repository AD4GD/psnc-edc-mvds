package psnc;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.eclipse.edc.connector.controlplane.catalog.spi.policy.CatalogPolicyContext;
import org.eclipse.edc.participant.spi.ParticipantAgent;
import org.eclipse.edc.policy.engine.spi.PolicyEngine;
import org.eclipse.edc.policy.model.Policy;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.persistence.EdcPersistenceException;
import org.eclipse.edc.sql.QueryExecutor;
import org.eclipse.edc.transaction.datasource.spi.DataSourceRegistry;
import org.eclipse.edc.transaction.spi.TransactionContext;

import java.sql.SQLException;
import java.util.List;

import static java.util.stream.Collectors.joining;

/**
 * Which of the access policies in the cache a requester satisfies, evaluated by the policy engine in the catalog scope
 * as a provider would.
 */
public class AccessPolicyEvaluator {

    // the cache's form of each distinct policy, so the query can match it back with jsonb equality
    private static final String DISTINCT_POLICIES = "SELECT DISTINCT p.policy::text FROM edc_federated_catalog" +
            " CROSS JOIN LATERAL jsonb_array_elements(access_policies) AS p(policy)";

    private final PolicyEngine policyEngine;
    private final ObjectMapper mapper;
    private final DataSourceRegistry dataSourceRegistry;
    private final String dataSourceName;
    private final TransactionContext transactionContext;
    private final QueryExecutor queryExecutor;
    private final Monitor monitor;

    public AccessPolicyEvaluator(PolicyEngine policyEngine, ObjectMapper mapper, DataSourceRegistry dataSourceRegistry, String dataSourceName,
                                 TransactionContext transactionContext, QueryExecutor queryExecutor, Monitor monitor) {
        this.policyEngine = policyEngine;
        this.mapper = mapper;
        this.dataSourceRegistry = dataSourceRegistry;
        this.dataSourceName = dataSourceName;
        this.transactionContext = transactionContext;
        this.queryExecutor = queryExecutor;
        this.monitor = monitor;
    }

    public AllowedAccessPolicies allowedFor(ParticipantAgent agent) {
        var allowed = cachedPolicies().stream()
                .filter(policy -> satisfies(agent, policy))
                .collect(joining(",", "[", "]"));
        return new AllowedAccessPolicies(allowed);
    }

    boolean satisfies(ParticipantAgent agent, String cachedPolicy) {
        try {
            var result = policyEngine.evaluate(mapper.readValue(cachedPolicy, Policy.class), new CatalogPolicyContext(agent));
            return result.succeeded();
        } catch (JsonProcessingException e) {
            monitor.warning("Access policy in the catalog cache does not parse, its offers stay hidden: " + e.getMessage());
            return false;
        }
    }

    private List<String> cachedPolicies() {
        return transactionContext.execute(() -> {
            try (var connection = dataSourceRegistry.resolve(dataSourceName).getConnection();
                 var policies = queryExecutor.query(connection, true, resultSet -> resultSet.getString(1), DISTINCT_POLICIES)) {
                return policies.toList();
            } catch (SQLException e) {
                throw new EdcPersistenceException(e);
            }
        });
    }
}
