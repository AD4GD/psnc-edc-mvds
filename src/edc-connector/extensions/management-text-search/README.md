# Management API Text Search

Adds the `text:contains` criterion to the management API queries of assets, policy definitions and contract
definitions (`POST .../assets/request`, `.../policydefinitions/request`, `.../contractdefinitions/request`, on v3
and on the virtual connector's v5beta). The data dashboard uses it to search and page these lists on the server
instead of loading every entry.

The extension provides the `AssetStatements`, `SqlPolicyStoreStatements` and `ContractDefinitionStatements` that
the stock SQL stores inject as optional. Criteria other than `text:contains` go through the stock Postgres
translation unchanged. It is part of the virtual launcher in persistence mode only (`-Ppersistence=true`).

## Query contract

```json
{
  "@context": ["https://w3id.org/edc/connector/management/v2"],
  "@type": "QuerySpec",
  "sortField": "id",
  "limit": 21,
  "offset": 0,
  "filterExpression": [
    { "@type": "Criterion", "operandLeft": "id", "operator": "text:contains", "operandRight": "baltic" }
  ]
}
```

- `operandLeft` must name a real field, because the API validates it; `id` works for all three. The search is not
  limited to that field.
- `operandRight` is a non-blank string. It is matched as a case-insensitive substring; `%`, `_` and `\` in it are
  literal characters.
- Several `text:contains` criteria must all match (AND), together with any other criteria. `limit` and `offset`
  apply after the search.
- Give every criterion `"@type": "Criterion"`. The management context defines `operandLeft`, `operator` and
  `operandRight` only for typed criteria, so the API answers untyped ones with HTTP 400.

## What is searched

| Entity | Fields |
|---|---|
| Asset | id; plain property values (name, content type, ...); literal (`@value`) values of nested JSON-LD such as `metadata` (title, description, keywords, ...) |
| Policy definition | id; assignee; operands of the constraints in permissions, prohibitions and obligations (e.g. `research`, or a leftOperand IRI) |
| Contract definition | id; access and contract policy ids; the values its asset selector compares with (usually asset ids) |

Asset property names, JSON-LD types and IRIs are not searched. Private properties and data addresses are not
searched either.

With in-memory stores (no persistence) `text:contains` only compares the `operandLeft` field.

## Tests

- Unit tests: `./gradlew -Ppersistence=true :extensions:management-text-search:test`.
- End to end against the devstack: [test_management_search.py](../../../../tests/smoke/test_management_search.py)
  (`./smoke-tests -k management_search` in `bin/`).
