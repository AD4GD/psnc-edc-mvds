package pl.psnc.edc.extension.jti;

import org.eclipse.edc.sql.QueryExecutor;
import org.eclipse.edc.transaction.datasource.spi.DataSourceRegistry;
import org.eclipse.edc.transaction.spi.NoopTransactionContext;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.sql.Connection;
import java.sql.SQLException;
import javax.sql.DataSource;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class LegacyJtiEntriesTest {

    private static final String ANY_WITHOUT_EXPIRY =
            "SELECT EXISTS (SELECT 1 FROM edc_jti_validation WHERE expires_at IS NULL)";

    private final Connection connection = mock();
    private final QueryExecutor queryExecutor = mock();
    private final DataSourceRegistry dataSourceRegistry = mock();
    private final LegacyJtiEntries entries = new LegacyJtiEntries(dataSourceRegistry, "default",
            new NoopTransactionContext(), queryExecutor);

    @BeforeEach
    void setUp() throws SQLException {
        DataSource dataSource = mock();
        when(dataSource.getConnection()).thenReturn(connection);
        when(dataSourceRegistry.resolve("default")).thenReturn(dataSource);
    }

    @Test
    void purge_emptiesTheTableWhenEntriesWithoutExpiryExist() {
        when(queryExecutor.single(eq(connection), eq(false), any(), eq(ANY_WITHOUT_EXPIRY))).thenReturn(true);

        assertThat(entries.purge()).isTrue();

        verify(queryExecutor).execute(connection, "TRUNCATE edc_jti_validation");
    }

    @Test
    void purge_leavesTheTableWhenEveryEntryExpires() {
        when(queryExecutor.single(eq(connection), eq(false), any(), eq(ANY_WITHOUT_EXPIRY))).thenReturn(false);

        assertThat(entries.purge()).isFalse();

        verify(queryExecutor, never()).execute(any(), anyString());
    }
}
