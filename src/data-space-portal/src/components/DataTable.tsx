import React from "react";

interface Column<T> {
  header: string;
  render: (row: T) => React.ReactNode;
  stopPropagation?: boolean;
}

interface DataTableProps<T> {
  columns: Column<T>[];
  rows: T[];
  keyFn: (row: T) => string;
  loading: boolean;
  error?: string;
  emptyMessage?: string;
  onRefresh?: () => void;
  onRowClick?: (row: T) => void;
  title?: string;
  headerExtra?: React.ReactNode;
  /** When set, rows are paginated client-side with this many rows per page. */
  pageSize?: number;
}

export function DataTable<T>({
  columns,
  rows,
  keyFn,
  loading,
  error,
  emptyMessage = "No data found.",
  onRefresh,
  onRowClick,
  title,
  headerExtra,
  pageSize,
}: DataTableProps<T>) {
  const [page, setPage] = React.useState(0);
  const totalPages = pageSize ? Math.max(1, Math.ceil(rows.length / pageSize)) : 1;

  // Keep the current page in range when the row set shrinks (e.g. after refresh).
  React.useEffect(() => {
    if (page > totalPages - 1) setPage(totalPages - 1);
  }, [page, totalPages]);

  const visibleRows =
    pageSize ? rows.slice(page * pageSize, page * pageSize + pageSize) : rows;

  return (
    <div className="page">
      <div className="page-header">
        {title && <h1>{title}</h1>}
        <div className="page-header-actions">
          {headerExtra}
          {onRefresh && (
            <button className="btn btn-secondary btn-sm" onClick={onRefresh} disabled={loading}>
              {loading ? "Refreshing..." : "⟳ Refresh"}
            </button>
          )}
        </div>
      </div>

      {error && <div className="error-banner">{error}</div>}

      {loading ? (
        <p>Loading...</p>
      ) : rows.length === 0 ? (
        <p>{emptyMessage}</p>
      ) : (
        <div className="table-wrapper">
          <table className="data-table">
            <thead>
              <tr>
                {columns.map((col, i) => (
                  <th key={i}>{col.header}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {visibleRows.map((row) => (
                <tr
                  key={keyFn(row)}
                  onClick={onRowClick ? () => onRowClick(row) : undefined}
                  className={onRowClick ? "clickable-row" : undefined}
                >
                  {columns.map((col, i) => (
                    <td
                      key={i}
                      onClick={col.stopPropagation ? (e) => e.stopPropagation() : undefined}
                    >
                      {col.render(row)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>

          {pageSize && totalPages > 1 && (
            <div className="table-pagination">
              <button
                className="btn btn-secondary btn-sm"
                onClick={() => setPage((p) => Math.max(0, p - 1))}
                disabled={page === 0}
              >
                ← Prev
              </button>
              <span className="table-pagination-info">
                Page {page + 1} of {totalPages}
              </span>
              <button
                className="btn btn-secondary btn-sm"
                onClick={() => setPage((p) => Math.min(totalPages - 1, p + 1))}
                disabled={page >= totalPages - 1}
              >
                Next →
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
