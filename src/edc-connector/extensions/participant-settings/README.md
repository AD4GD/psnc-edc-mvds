# participant-settings

Settings a participant changes at runtime, without touching the connector's configuration or restarting it.
Each participant context has its own.

```
GET   /api/management/v5beta/participants/<ctx>/settings
PATCH /api/management/v5beta/participants/<ctx>/settings
```

Plain JSON, role `participant` (or `admin`), scopes `management-api:read` / `management-api:write`.

```json
{
  "federatedCatalogs": {"value": [{"name": "default", "type": "dsp", "address": "...", "id": "did:web:..."}], "default": true},
  "federatedCatalogs.public.apiKey": {"sensitive": true, "set": true}
}
```

- `GET` shows the settings the participant set, and the defaults of the ones it did not (`"default": true`, taken
  from the connector configuration).
- `PATCH` takes an object of the settings to change, all or none: a value replaces the stored one, `null` removes it
  (the default comes back). Unknown keys and invalid values answer 400.
- Secrets (`"sensitive": true`) are not in the view, only whether they are set. Sending a new value overwrites them.
  The participant reads one back with `GET .../settings/<key>/secret` (`{"value": ...}`, 404 when it is not set or
  not a secret); the dashboard calls it only when its user asks to see the key.

## Identity

```
GET /api/management/v5beta/participants/<ctx>/identity   ->   {"participantId": "did:web:..."}
```

The participant's own DID, read-only, same roles and `management-api:read`. EDC's participant context API, which
holds it, is closed to the `participant` role; the data dashboard needs it to tell whether a contract policy admits
the viewer.

## Storage

- values: entries `psnc.settings.<key>` of the participant context's configuration (EDC's
  `ParticipantContextConfiguration`, SQL store). `participant-context-config-seed` refreshes the default context
  from the connector configuration on every boot and keeps these entries.
- secrets: the connector's vault, scoped to the participant context, alias `psnc-settings-<key>`; the configuration
  holds only a marker that the secret is set. Not `privateEntries` of the configuration: those need an AES key the
  connector is not configured with.

EDC's own `/config` endpoint edits the whole configuration and is for `admin`/`provisioner` only; this one lets a
participant change only the registered keys.

## Adding a setting

An extension injects `ParticipantSettings`, registers its keys and reads them per request:

```java
settings.register(SettingDefinition.value("myKey", value -> Result.success(), () -> Json.createValue("default")));
settings.register(SettingDefinition.secret(Pattern.compile("myKey\\.[a-z]+\\.token")));
...
settings.value(participantContextId, "myKey");    // stored value or default
settings.secret(participantContextId, "myKey.x.token");
```

Only code that reads a setting per request sees a change at once; settings EDC reads at boot (ports, vault, most
`edc.*` keys) cannot be moved here.
