package pl.psnc.edc.dataspace.sql;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential;
import org.eclipse.edc.spi.persistence.EdcPersistenceException;
import org.eclipse.edc.sql.QueryExecutor;
import org.eclipse.edc.transaction.datasource.spi.DataSourceRegistry;
import org.eclipse.edc.transaction.spi.TransactionContext;
import pl.psnc.edc.dataspace.VerifiedCredential;
import pl.psnc.edc.dataspace.VerifiedCredentialStore;

import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.Instant;
import java.util.List;

class SqlVerifiedCredentialStore implements VerifiedCredentialStore {

    private final DataSourceRegistry dataSourceRegistry;
    private final String dataSourceName;
    private final TransactionContext transactionContext;
    private final QueryExecutor queryExecutor;
    private final ObjectMapper mapper;

    SqlVerifiedCredentialStore(DataSourceRegistry dataSourceRegistry, String dataSourceName, TransactionContext transactionContext,
                               QueryExecutor queryExecutor, ObjectMapper mapper) {
        this.dataSourceRegistry = dataSourceRegistry;
        this.dataSourceName = dataSourceName;
        this.transactionContext = transactionContext;
        this.queryExecutor = queryExecutor;
        this.mapper = mapper;
    }

    @Override
    public List<VerifiedCredential> find(String verifier, String holder) {
        return transactionContext.execute(() -> {
            try (var connection = connection();
                 var rows = queryExecutor.query(connection, false, this::read,
                         "SELECT credential_id, credential, checked_at FROM psnc_verified_credential WHERE verifier = ? AND holder = ?", verifier, holder)) {
                return rows.toList();
            } catch (SQLException e) {
                throw new EdcPersistenceException(e);
            }
        });
    }

    @Override
    public void save(String verifier, String holder, VerifiedCredential credential) {
        var expiry = credential.credential().getExpirationDate();
        execute("INSERT INTO psnc_verified_credential (verifier, holder, credential_id, credential, expires_at, checked_at) VALUES (?, ?, ?, ?::json, ?, ?) " +
                        "ON CONFLICT (verifier, holder, credential_id) DO UPDATE SET credential = EXCLUDED.credential, expires_at = EXCLUDED.expires_at, checked_at = EXCLUDED.checked_at",
                verifier, holder, credential.id(), write(credential.credential()), expiry == null ? null : expiry.toEpochMilli(), credential.checkedAt().toEpochMilli());
    }

    @Override
    public void deleteExpired(String verifier, String holder, Instant now) {
        execute("DELETE FROM psnc_verified_credential WHERE verifier = ? AND holder = ? AND expires_at < ?", verifier, holder, now.toEpochMilli());
    }

    private VerifiedCredential read(ResultSet row) throws SQLException {
        try {
            return new VerifiedCredential(row.getString("credential_id"), mapper.readValue(row.getString("credential"), VerifiableCredential.class),
                    Instant.ofEpochMilli(row.getLong("checked_at")));
        } catch (JsonProcessingException e) {
            throw new EdcPersistenceException(e);
        }
    }

    private String write(VerifiableCredential credential) {
        try {
            return mapper.writeValueAsString(credential);
        } catch (JsonProcessingException e) {
            throw new EdcPersistenceException(e);
        }
    }

    private void execute(String sql, Object... arguments) {
        transactionContext.execute(() -> {
            try (var connection = connection()) {
                queryExecutor.execute(connection, sql, arguments);
            } catch (SQLException e) {
                throw new EdcPersistenceException(e);
            }
        });
    }

    private Connection connection() throws SQLException {
        return dataSourceRegistry.resolve(dataSourceName).getConnection();
    }
}
