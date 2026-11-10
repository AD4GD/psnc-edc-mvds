import csv
import gzip
import os
import struct
import zipfile
import zlib
from io import BytesIO, StringIO

import jwt
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, StreamingResponse
from jwt import PyJWKClient

app = FastAPI()

IP = "0.0.0.0"  # nosec
PORT = 5000  # nosec

# --- Keycloak bearer-token protection (local dev, for testing the data-plane OAuth2 extension) ---
KEYCLOAK_JWKS_URL = os.getenv(
    "KEYCLOAK_JWKS_URL",
    "http://provider.keycloak.localhost/realms/Organizations/protocol/openid-connect/certs",
)
KEYCLOAK_ISSUER = os.getenv("KEYCLOAK_ISSUER")  # optional; if unset, issuer is not verified

_jwks_client = PyJWKClient(KEYCLOAK_JWKS_URL)  # keys are fetched lazily on the first request


def verify_token(authorization: str = Header(default=None)):
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing or malformed Authorization header")
    token = authorization.split(" ", 1)[1]
    try:
        signing_key = _jwks_client.get_signing_key_from_jwt(token)
        return jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            issuer=KEYCLOAK_ISSUER,  # None -> issuer check skipped
            options={"verify_aud": False},
        )
    except Exception as e:
        raise HTTPException(status_code=401, detail=f"Invalid token: {e}")


@app.get("/data/{extra_path:path}")
async def get_data(extra_path: str, request: Request):
    # Get query parameters
    query_params = dict(request.query_params)

    # Get headers
    headers = dict(request.headers)

    # Return JSON response showing request data
    return {"extra_path": extra_path, "query_params": query_params, "headers": headers}


# Byte i of /ranges/{size} is i % 256, so a test can check any range it gets back
@app.get("/ranges/{size}")
async def get_ranges(size: int, requested: str = Header(default=None, alias="Range")):
    body = bytes(i % 256 for i in range(size))
    headers = {"Accept-Ranges": "bytes", "ETag": f'"ranges-{size}"'}
    if not requested:
        return Response(content=body, media_type="application/octet-stream", headers=headers)
    start, _, end = requested.removeprefix("bytes=").partition("-")
    if not start:  # bytes=-n: the last n bytes
        start, end = max(size - int(end), 0), str(size - 1)
    start, end = int(start), min(int(end) if end else size - 1, size - 1)
    if start >= size or start > end:
        return Response(status_code=416, headers={**headers, "Content-Range": f"bytes */{size}"})
    return Response(content=body[start:end + 1], status_code=206, media_type="application/octet-stream",
                    headers={**headers, "Content-Range": f"bytes {start}-{end}/{size}"})


# Gzip-encoded when the client accepts it, like a web server with compression on
@app.get("/gzip/{size}")
async def get_gzip(size: int, accept_encoding: str = Header(default="")):
    body = bytes(i % 256 for i in range(size))
    if "gzip" in accept_encoding:
        return Response(content=gzip.compress(body), media_type="application/octet-stream", headers={"Content-Encoding": "gzip"})
    return Response(content=body, media_type="application/octet-stream")


# PUSH destination for tests: keeps the last body sent to each key, in memory
received: dict[str, tuple[bytes, str]] = {}


@app.post("/sink/{key:path}")
async def receive(key: str, request: Request):
    received[key] = (await request.body(), request.headers.get("content-type", "application/octet-stream"))
    return Response(status_code=204)


@app.get("/sink/{key:path}")
async def sent(key: str):
    if key not in received:
        raise HTTPException(status_code=404, detail="nothing received under this key")
    body, content_type = received[key]
    return Response(content=body, media_type=content_type)


# Keycloak-protected endpoint: rejects requests without a valid Keycloak bearer token.
# Used to verify the data-plane-oauth2-access-token extension attaches a valid token.
# example settings for an asset:
# oauth2:tokenUrl: http://provider.keycloak.localhost/realms/Organizations/protocol/openid-connect/token
# oauth2:clientId: provider-connector
# oauth2:clientSecret: <secret>
# service accounts should be enabled for the client
@app.get("/protected/data")
async def get_protected_data(claims: dict = Depends(verify_token)):
    return {
        "message": "OAuth2 token accepted - extension works",
        "client": claims.get("azp") or claims.get("clientId"),
        "subject": claims.get("sub"),
    }


# Endpoint returning plain text
@app.get("/formats/text", response_class=PlainTextResponse)
async def get_text():
    return "This is plain text data."


# Endpoint returning HTML content
@app.get("/formats/html", response_class=HTMLResponse)
async def get_html():
    html_content = """
    <html>
        <head><title>HTML Response</title></head>
        <body>
            <h1>This is an HTML response</h1>
            <p>Served by FastAPI</p>
        </body>
    </html>
    """
    return html_content


# Endpoint returning binary data (e.g., an image or file)
@app.get("/formats/binary")
async def get_binary():
    binary_data = b"Binary data content here"  # Example binary content
    return Response(content=binary_data, media_type="application/octet-stream")


# Endpoint returning a file (e.g., a downloadable file)
@app.get("/formats/file")
async def get_file():
    file_path = "./assets/example.txt"  # Path to a file on your server
    return FileResponse(path=file_path, media_type="application/octet-stream", filename="example.txt")


# Endpoint returning streaming data
@app.get("/formats/stream")
async def get_stream():
    def stream_data():
        for i in range(5):  # Simulating streaming of data chunks
            yield f"Chunk {i}\n"

    return StreamingResponse(stream_data(), media_type="text/plain")


# Endpoint returning CSV data
@app.get("/formats/csv")
async def get_csv():
    # Generate CSV data in memory
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(["Column 1", "Column 2", "Column 3"])
    writer.writerow([1, 2, 3])
    writer.writerow([4, 5, 6])
    writer.writerow([7, 8, 9])
    output.seek(0)

    # Stream the CSV content
    return StreamingResponse(output, media_type="text/csv", headers={"Content-Disposition": "attachment; filename=data.csv"})


def png_sample(size: int = 16) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    # each row: filter byte 0, then one RGB pixel per column
    rows = b"".join(b"\x00" + b"".join(bytes((x * 16, y * 16, 128)) for x in range(size)) for y in range(size))
    header = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)  # 8-bit RGB
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


def zip_sample() -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("sample.img", bytes(range(256)) * 16)
        archive.writestr("sample.rel", "[VERSIO]\nVers=5\n")
    return buffer.getvalue()


# Binary samples for the file-format smoke tests. The zip stands in for a MiraMon .mmzx package.
SAMPLES = {
    "png": (png_sample(), "image/png"),
    "mmzx": (zip_sample(), "application/zip"),
}


def sample(kind: str) -> bytes:
    if kind not in SAMPLES:
        raise HTTPException(status_code=404, detail=f"no sample '{kind}', try one of {sorted(SAMPLES)}")
    return SAMPLES[kind][0]


# A sample with its own media type
@app.get("/formats/sample/{kind}")
async def get_sample(kind: str):
    return Response(content=sample(kind), media_type=SAMPLES[kind][1])


# The same bytes from a source that does not say what it serves
@app.get("/formats/untyped/{kind}")
async def get_untyped_sample(kind: str):
    return Response(content=sample(kind), media_type="application/octet-stream")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=IP, port=PORT)
