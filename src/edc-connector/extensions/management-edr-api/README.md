# Management EDR API

The EDR cache of one participant context, on the management API v5beta:

| method | path | |
| --- | --- | --- |
| `POST` | `/v5beta/participants/{participantContextId}/edrs/request` | the context's EDR entries; takes an optional `QuerySpec` |
| `GET` | `/v5beta/participants/{participantContextId}/edrs/{transferProcessId}/dataaddress` | the EDR (endpoint, authorization) of a started consumer-pull transfer |
| `DELETE` | `/v5beta/participants/{participantContextId}/edrs/{transferProcessId}` | removes the entry |

EDC 0.17 serves EDRs only on management v3 (`edr-cache-api`), which has no participant context: it lists and
resolves the entries of every context, so on a virtual connector any token read the data-plane tokens of other
tenants. The launcher leaves v3 out (DEM-829) and serves this instead.

Roles and scopes are those of the stock v5beta APIs (`admin` or `participant`; `management-api:read`, `:write` for
`DELETE`). An entry is found only under the context that owns it, for `admin` and `provisioner` callers too; another
context's entry answers 404. The entries carry the fields of EDC's v3 response.
