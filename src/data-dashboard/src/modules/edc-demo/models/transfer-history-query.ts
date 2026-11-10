export interface TransferHistoryFilter {
  text: string;
  from: Date | null;
  to: Date | null;
}

export const EMPTY_TRANSFER_FILTER: TransferHistoryFilter = { text: '', from: null, to: null };

/** A date range whose start is after its end, the only invalid one; the same day is a whole day. */
export function dateRangeError(from: Date | null, to: Date | null): string | null {
  return from && to && startOfDay(from) > startOfDay(to) ? 'From must not be after To' : null;
}

/** One page of the history, newest first, plus one extra row to tell whether a next page exists. */
export function transferHistoryQuery(filter: TransferHistoryFilter, pageIndex: number, pageSize: number) {
  return {
    limit: pageSize + 1,
    offset: pageIndex * pageSize,
    sortField: 'createdAt',
    sortOrder: 'DESC' as const,
    filterExpression: criteria(filter),
  };
}

function criteria(filter: TransferHistoryFilter): any[] {
  const result: any[] = [];
  // the connector's text search: a case-insensitive substring of the transfer id, asset id, contract id or correlation id
  // (operandLeft only has to name a real field)
  const text = filter.text.trim();
  if (text) {
    result.push({ operandLeft: 'id', operator: 'text:contains', operandRight: text });
  }
  // createdAt is epoch milliseconds and the query takes it only as a number; both ends are whole local days
  if (filter.from) {
    result.push({ operandLeft: 'createdAt', operator: '>=', operandRight: startOfDay(filter.from).getTime() });
  }
  if (filter.to) {
    result.push({ operandLeft: 'createdAt', operator: '<=', operandRight: endOfDay(filter.to).getTime() });
  }
  return result;
}

function startOfDay(date: Date): Date {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate());
}

function endOfDay(date: Date): Date {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate(), 23, 59, 59, 999);
}
