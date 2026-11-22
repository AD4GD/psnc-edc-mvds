# JTI Validation Expiry

Keeps the `edc_jti_validation` table bounded. It is part of the virtual launcher in persistence mode only
(`-Ppersistence=true`).

## The problem

The connector rejects a replayed DCP token by remembering the `jti` (JWT id) of every self-issued token it receives
with a DSP request: catalog requests, negotiation and transfer messages. The row is written once the token's signature
is verified, before the caller's credentials are checked, so rejected callers add rows too.

EDC 0.17.0 stores these rows without an expiry (`expires_at` is NULL), and its reaper deletes only rows whose expiry
has passed, so the table grows by one row per request forever (about 170 bytes with its index). On CEADS production a
client sending catalog requests back-to-back grew it to about 11 million rows and filled the database volume
(DEM-819). The reaper also stops for good after one database error. EDC fixed the expiry in 1.0.0-RC5; 0.17.x and
0.18.x still have the bug.

## What the extension does

- Wraps EDC's `JtiValidationStore`. An entry stored without an expiry gets `now + psnc.jti.validation.ttl.seconds`,
  so the reaper deletes it after that time. A database error in the reaper is logged and the next run goes ahead.
- At start, empties the table with `TRUNCATE` if it holds rows without an expiry. This removes the rows of earlier
  versions once, and frees their disk space at once. It also drops the entries of the last minutes, so a token received
  just before the restart could be replayed while it is still valid.

| Setting | Default | |
| --- | --- | --- |
| `psnc.jti.validation.ttl.seconds` | `3600` | How long a token id is kept. Must exceed the lifetime of the tokens the connector accepts; a token that outlives it can be replayed afterwards. |
| `edc.sql.store.jti.datasource` | `default` | The JTI store's own datasource setting. |

Remove the extension after upgrading to an EDC version that stores the token's expiry.
