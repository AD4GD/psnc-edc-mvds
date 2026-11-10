import { dateRangeError, EMPTY_TRANSFER_FILTER, transferHistoryQuery } from './transfer-history-query';

describe('transferHistoryQuery', () => {
  it('pages newest first and asks for one row more than the page', () => {
    const query = transferHistoryQuery(EMPTY_TRANSFER_FILTER, 2, 20);

    expect(query.limit).toBe(21);
    expect(query.offset).toBe(40);
    expect(query.sortField).toBe('createdAt');
    expect(query.sortOrder).toBe('DESC');
    expect(query.filterExpression).toEqual([]);
  });

  it('searches the ids with the connector text search, trimmed', () => {
    const query = transferHistoryQuery({ ...EMPTY_TRANSFER_FILTER, text: '  Ab_c% ' }, 0, 10);

    expect(query.filterExpression).toEqual([{ operandLeft: 'id', operator: 'text:contains', operandRight: 'Ab_c%' }]);
  });

  it('turns the dates into the first and the last millisecond of their local days', () => {
    const from = new Date(2026, 10, 3, 15, 30);
    const to = new Date(2026, 10, 5, 8, 0);

    const [start, end] = transferHistoryQuery({ ...EMPTY_TRANSFER_FILTER, from, to }, 0, 10).filterExpression;

    expect(start).toEqual({ operandLeft: 'createdAt', operator: '>=', operandRight: new Date(2026, 10, 3).getTime() });
    expect(end).toEqual({ operandLeft: 'createdAt', operator: '<=', operandRight: new Date(2026, 10, 5, 23, 59, 59, 999).getTime() });
    expect(typeof start.operandRight).toBe('number');
  });

  it('takes either end of the range alone', () => {
    const day = new Date(2026, 10, 3);

    expect(transferHistoryQuery({ ...EMPTY_TRANSFER_FILTER, from: day }, 0, 10).filterExpression.length).toBe(1);
    expect(transferHistoryQuery({ ...EMPTY_TRANSFER_FILTER, to: day }, 0, 10).filterExpression.length).toBe(1);
  });
});

describe('dateRangeError', () => {
  const day = (d: number, hour = 12) => new Date(2026, 10, d, hour);

  it('rejects a start after the end', () => {
    expect(dateRangeError(day(5), day(3))).toBeTruthy();
  });

  it('accepts an ordered range, the same day and a missing end', () => {
    expect(dateRangeError(day(3), day(5))).toBeNull();
    expect(dateRangeError(day(3, 23), day(3, 1))).toBeNull();
    expect(dateRangeError(day(3), null)).toBeNull();
    expect(dateRangeError(null, day(3))).toBeNull();
  });
});
