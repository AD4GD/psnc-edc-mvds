# data-plane-public-api-v2

Our copy of the EDC public data plane API, which upstream dropped in 0.17: the endpoint of a PULL EDR
(`/api/public`). On top of the upstream code it selects distributions (`/distributions/<id>`, see
[dcat-distributions](../dcat-distributions/README.md)) and passes HTTP headers.

## Query parameters

With `proxyQueryParams=true` the query of the consumer's request reaches the source. The stock pipeline would
replace the query of the source URL (`baseUrl` or a distribution URL) by it; here the two are merged
(`SourceQuery`): the provider's parameters stay, the consumer's others are added, and for the same name the provider's
value wins (every value of that name in the request is dropped). A provider puts a filter or a fixed area into the URL
and the consumer cannot remove it. With `proxyQueryParams=false` the request's parameters are ignored and the
source URL's query is used as it is.

## HTTP headers

For an `HttpData` source the API calls the source itself (`HttpSourceProxy`) instead of the stock pipeline, which
answered every request with `200` and the content type only. The request to the source is built by the stock
`HttpRequestParamsProvider`, so the DataAddress settings (auth, `header:*`, `proxyPath`, `proxyMethod`, ...) apply
as before.

Client headers that reach the source:

| Header | Why |
| --- | --- |
| `Range`, `If-Range` | resumed and partial downloads |
| `If-Match`, `If-None-Match`, `If-Modified-Since`, `If-Unmodified-Since` | conditional requests, caches |
| `Accept`, `Accept-Language` | content negotiation |

A header the DataAddress sets itself is never overridden by the client. The source is always asked for
`Accept-Encoding: identity`: a body the data plane decompresses loses its `Content-Length`, and a byte range of a
compressed body cannot be decompressed on its own. The answer to the consumer was never compressed, so only the
leg from the source to the provider grows.

### The size of the data

`Content-Length` is passed whenever the source sends it, so a consumer knows the size when a download starts
(consumer-backend's `totalBytes`, the dashboard's progress bar) and sees a truncated download as an error. Before a
download, `HEAD` on the EDR endpoint answers with the headers only, and `Range: bytes=0-0` gives the total in
`Content-Range`. A source that streams without a length (chunked) still gives none; for the catalog a provider can
publish `dcat:byteSize` on a distribution.

Source headers that reach the client: `Content-Type`, `Content-Length`, `Content-Range`, `Accept-Ranges`, `ETag`,
`Last-Modified`, `Content-Disposition`, `Content-Language`, `Cache-Control`, `Expires`.

Statuses that reach the client: every `2xx`, `304`, `412` and `416`, the last three without the source's body (its
own error page, which may name its paths). Any other status of the source is a `500` with the code in the error, as
before. When the source cannot be reached the error is generic; the cause, which names the source's host, is only
logged by the provider.

### Why not every header

- `Authorization` holds the consumer's EDR token: forwarded, it would hand the token to the provider's backend.
- Headers the DataAddress sets (an API key, `header:*`) must stay the provider's: a client value would replace the
  provider's credentials with the consumer's.
- `Cookie`, `X-Forwarded-*`, `Forwarded`, `X-Real-IP` carry the consumer's and the proxy's details to a backend
  that should not see them, and some backends trust them for access decisions.
- Hop-by-hop headers (`Connection`, `Transfer-Encoding`, `TE`, `Upgrade`, `Host`, `Content-Length`) belong to one
  connection and must not be forwarded (RFC 9110, section 7.6.1).
- In the response, `Set-Cookie`, `Location` and `Server` would expose the source's session, internal address or
  software, which the data plane exists to hide.

A header that is safe and needed goes into the lists in `HttpSourceProxy`.
