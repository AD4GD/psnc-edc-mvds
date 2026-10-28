# Data source

Microservice which simulates an HTTP data resource, is used for local development only.

`/formats/*` serves payloads of different types. `/formats/sample/{kind}` (`png`, `mmzx`) answers
with the sample's media type and `/formats/untyped/{kind}` with `application/octet-stream`, like a
source that does not say what it serves; the file-format smoke tests use both.
