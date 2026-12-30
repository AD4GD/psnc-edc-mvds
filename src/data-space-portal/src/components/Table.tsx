import { useState, type ReactNode } from "react";
import type { PagedResult } from "../api/apiContext";
import { Pager } from "./Pager";
import { Empty, QueryView } from "./ui";

export interface Column<T> {
  header: string;
  cell: (row: T) => ReactNode;
  width?: string;
}

interface TableProps<T> {
  columns: Column<T>[];
  rows: T[];
  rowKey: (row: T) => string;
  onRowClick?: (row: T) => void;
  empty?: ReactNode;
  /** Rows held in memory are shown this many at a time. */
  pageSize?: number;
  /** The next rows are loading; the current ones stay visible meanwhile. */
  busy?: boolean;
}

export function Table<T>({ columns, rows, rowKey, onRowClick, empty = "Nothing to show.", pageSize = 25, busy }: TableProps<T>) {
  const [offset, setOffset] = useState(0);
  if (rows.length === 0) return <Empty>{empty}</Empty>;
  const start = offset < rows.length ? offset : Math.floor((rows.length - 1) / pageSize) * pageSize;
  return (
    <>
      <div className={busy ? "ptf-table-wrap ptf-busy" : "ptf-table-wrap"} aria-busy={busy || undefined}>
        <table className="ptf-table">
          <thead>
            <tr>
              {columns.map((c) => (
                <th key={c.header} style={c.width ? { width: c.width } : undefined}>
                  {c.header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.slice(start, start + pageSize).map((row) => (
              <tr key={rowKey(row)} className={onRowClick ? "clickable" : undefined} onClick={onRowClick ? () => onRowClick(row) : undefined}>
                {columns.map((c) => (
                  <td key={c.header}>{c.cell(row)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Pager offset={start} limit={pageSize} total={rows.length} onChange={setOffset} />
    </>
  );
}

/** A table of one page of a list the hub pages, with the page controls under it. */
export function PagedTable<T>({ query, ...table }: Omit<TableProps<T>, "rows" | "pageSize" | "busy"> & { query: PagedResult<T> }) {
  return (
    <QueryView query={query}>
      {(page) => (
        <>
          <Table {...table} rows={page.items} pageSize={query.limit} busy={query.loading} />
          <Pager offset={query.offset} limit={query.limit} total={page.total} onChange={query.setOffset} />
        </>
      )}
    </QueryView>
  );
}
