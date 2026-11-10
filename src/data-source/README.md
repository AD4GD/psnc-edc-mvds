# Data source

Microservice which simulates an HTTP data resource, is used for local development only.

`/formats/*` serves payloads of different types. `/formats/sample/{kind}` (`png`, `mmzx`) answers
with the sample's media type and `/formats/untyped/{kind}` with `application/octet-stream`, like a
source that does not say what it serves; the file-format smoke tests use both.

`POST /sink/{key}` keeps the body it receives and `GET /sink/{key}` returns it (in memory, until a restart): a
destination for PUSH transfers in the distribution smoke tests.

`GET /ranges/{size}` serves `size` bytes, byte `i` being `i % 256`, and answers a single `Range: bytes=a-b` with
206 and `Content-Range` (416 past the end): the source of the range smoke test. `GET /gzip/{size}` serves
the same bytes gzip-encoded when the request accepts gzip, like a web server with compression on.
