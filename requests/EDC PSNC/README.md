# EDC PSNC Bruno Collection

Kolekcja requestów API dla Eclipse Dataspace Connector (EDC) w narzędziu Bruno.

## Bruno

[Bruno](https://www.usebruno.com/) to opensource'owe narzędzie do testowania API (alternatywa dla Postmana/Insomnia). Kolekcje są przechowywane jako pliki lokalne w repozytorium, co ułatwia współdzielenie i wersjonowanie.

### Instalacja Bruno

- **macOS**: `brew install bruno`
- **Windows/Linux**: Pobierz z [usebruno.com](https://www.usebruno.com/downloads)

## Otwieranie kolekcji

1. Uruchom Bruno
2. Kliknij **Open Collection** (lub `Cmd/Ctrl + O`)
3. Wskaż folder: `.../psnc-edc-mvds/requests/EDC PSNC`
4. Bruno załaduje kolekcję zawierającą wszystkie foldery z requestami

## Environments (środowiska)

Środowiska są w folderze `environments/`:

- **Local** – lokalny devstack (`*.localhost`)
- **BST2 CEADS Staging**, **BST2 CEADS Production** – deployment CEADS (EDC 0.17)
- **BST2 SAGE Staging**, **BST2 SAGE Production** – deployment SAGE (EDC 0.17)
- **BST2 DCP** – deployment DCP (consumer/provider)

Aktualne adresy usług są w tabeli FAQ i w `deployment/vars/`.

Zmienne `*_URL` zawierają sam adres hosta, bez ścieżki. Ścieżka (`/api/management/...`,
`/api/identity/...`, `/realms/Organizations/...`) jest jawną częścią URL-a w requeście, np.
`{{CONNECTOR_URL}}/api/management/v5beta/participants/{{CONNECTOR_CONTEXT_ID}}/assets`. Wyjątkiem są `*_DSP_URL` – to pełne adresy
protokołu DSP wysyłane w treści requestów.

### Wybieranie środowiska

1. W prawym górnym rogu Bruno wybierz dropdown **Environment**
2. Wybierz jedno z dostępnych środowisk (np. `Local`, `BST2 CEADS Staging`)
3. Zmienne ze środowiska (np. `{{CONNECTOR_URL}}`) zostaną automatycznie podstawione w requestach

### Wybór konektora i uczestnika

Na górze każdego środowiska są przełączniki – referencje do zmiennych konkretnego komponentu:

- `CONNECTOR_URL`, `CONNECTOR_CONTEXT_ID`, `CONNECTOR_KEYCLOAK_URL`, `CONNECTOR_USERNAME`,
  `CONNECTOR_PASSWORD` – konektor dla folderów `Connector` i `Data Transfer`, np.
  `{{EDWIN_CONNECTOR_URL}}`, `{{EDWIN_CONTEXT_ID}}`, `{{EDWIN_KEYCLOAK_URL}}`…
- `PARTICIPANT_*` (`IDENTITY_HUB_URL`, `CONTEXT_ID`, `DID`, `DSP_URL`, `IH_API_KEY`,
  `STS_CLIENT_SECRET`) – uczestnik dla folderów `Identity Hub` i `Federated Catalog/Targets`,
- `COUNTERPARTY_DID`, `COUNTERPARTY_DSP_URL` – strona przeciwna w katalogu, negocjacji,
  transferze i tokenie STS.

Prefiksy komponentów: `EDWIN`, `PUBLIC`, `FEDERATED_CATALOG`, lokalnie i w DCP
`PROVIDER`/`CONSUMER` (lokalnie też `VIRTUAL`). Przełączając konektor, zmień prefiks we
wszystkich pięciu zmiennych `CONNECTOR_*` naraz – jeśli `CONNECTOR_URL` i
`CONNECTOR_KEYCLOAK_URL` wskazują różne konektory, skrypt tokenu zatrzyma request z
komunikatem zamiast nieczytelnego `JWK not found for kid`.

Folder `Virtual Connector` działa na tenancie wirtualnego konektora `VIRTUAL_CONTEXT_ID`
(w CEADS/SAGE to alias na `PUBLIC_CONTEXT_ID`, czyli login tenanta).

### Autoryzacja do konektora

Management API konektora EDC 0.17 przyjmuje tylko token z Keycloaka; klucz `x-api-key`
zwraca 401. Skrypt pre-request folderów `Connector` i `Data Transfer` sam pobiera token, gdy
go brakuje, wygasa albo pochodzi z innego Keycloaka lub od innego użytkownika (np. po
przełączeniu konektora). Ręcznie można go pobrać requestem `Connector/Get Connector Token`. Lokalnie
użytkownik to `psnc` / `edc`.

Tokeny (`CONNECTOR_BEARER_TOKEN`, `VIRTUAL_CONNECTOR_BEARER_TOKEN`, `STS_ACCESS_TOKEN`) i
identyfikatory zapisywane przez requesty (`negotiation-id`, `contract-agreement-id`,
`transfer-process-id`) są zmiennymi runtime – żyją w pamięci Bruno, mają pierwszeństwo przed
wartościami ze środowiska i nie trafiają do plików ani do gita.

### Autoryzacja do wirtualnego konektora

Folder `Virtual Connector` (tworzenie tenantów, config, profile, dataplane'y) ma własny token:
skrypt pre-request pobiera go z `VIRTUAL_CONNECTOR_KEYCLOAK_URL` na konto
`VIRTUAL_CONNECTOR_USERNAME` / `VIRTUAL_CONNECTOR_PASSWORD` i odnawia tak samo jak token
konektora; ręcznie – `Virtual Connector/Get Superuser Token`. To musi być konto administrujące
konektorem (provisioner, atrybut `edc_role=provisioner`) – to samo, którego używa Data Space Hub
(`VIRTUAL_CONNECTOR_KC_USERNAME` / `_KC_PASSWORD`), nie zwykły tenant.

Gdy logowanie się nie uda, request zatrzymuje się z kodem HTTP i nazwą zmiennych do
sprawdzenia. W trybie Safe Bruno nie przekazuje treści odpowiedzi Keycloaka do skryptu – pełny
błąd (np. `invalid_grant`) widać w trybie Developer.

### Sekret STS (`Get STS Token`)

`<uczestnik>_STS_CLIENT_SECRET` trzeba ustawić ręcznie. Identity Hub
losuje sekret STS przy tworzeniu kontekstu uczestnika: zwraca go tylko w odpowiedzi na
`POST /api/identity/v1alpha/participants` (`clientSecret`) i zapisuje w swoim Vaulcie pod
aliasem `<participantContextId>-sts-secret` (pole `content`), np.
`vault kv get -field=content secret/psnc-sts-secret`. API nie pozwala go odczytać ani
zrotować, więc po odtworzeniu uczestnika lub devstacka stary sekret daje 401.

### Sekrety

Klucze API, hasła użytkowników konektorów, klucz superusera Identity Huba i dane logowania do Keycloaka dla BST2 są w
prywatnych repo inventory, więc w plikach środowisk stoi `{{ENTER_VALUE_HERE}}`. Wpisz je
lokalnie w Bruno i nie commituj.

## Wykonywanie requestów

### Struktura kolekcji

```
Connector/
  v5/              – to samo na management v5 (upstream, ścieżka `/v5`)
  v5beta/          – to samo na management v5beta (EDC 0.17, per participant context)
    Settings/      – ustawienia uczestnika: lista Federated Catalogs, ich klucze API, własny DID
Data Transfer/
  v5/              – katalog, negocjacje, porozumienia, transfery (management v5)
  v5beta/          – to samo na management v5beta (EDC 0.17), plus EDR
Federated Catalog/ – zapytania o katalog, lista crawlowanych uczestników (Targets), zaufani issuerzy (Data Space)
  DSP/             – katalog widziany przez uczestnika, przez jego konektor (tak pyta dashboard)
  Filtering/       – API katalogu z kluczem API: tylko oferty publiczne
Identity Hub/      – konteksty uczestników, VC, DID, token STS (Identity API v1alpha)
Virtual Connector/ – tenanty wirtualnego konektora (management v5beta)
Data Space Hub/    – rejestracja uczestników
```

### Management API v5 i v5beta

EDC 0.17 wystawia management API v5 pod ścieżką `v5beta`; dokumentacja
[management API](https://eclipse-edc.github.io/Connector/openapi/management-api/) opisuje już
nowszy upstream z `/v5`. Dlatego są dwa foldery z tymi samymi requestami:

- `v5beta/` – `{{CONNECTOR_URL}}/api/management/v5beta/participants/{{CONNECTOR_CONTEXT_ID}}/...`;
  tego używaj z EDC 0.17,
- `v5/` – `{{CONNECTOR_URL}}/api/management/{{MANAGEMENT_V5}}/participants/...` z
  `MANAGEMENT_V5=v5`; na EDC 0.17 zwraca 404, zadziała po aktualizacji EDC.

`CONNECTOR_CONTEXT_ID` to kontekst wybranego konektora (np. `edwin`, lokalnie `anonymous`).

Różnice względem dokumentacji upstream: w 0.17 asset nadal ma `dataAddress` (upstream ma
`dataplaneMetadata`), a EDR (`edrs`) w v5beta dodaje nasze rozszerzenie `management-edr-api`.
Management v3 nie jest wystawiane (DEM-829): ignorowało tenanta, więc każdy token widział cudze
assety i EDR-y.

v5 wymaga tokenu z claimem `role` (`participant`, a dla `Virtual Connector` `provisioner`),
`participant_context_id` istniejącym jako kontekst w konektorze i scope'ami
`management-api:read`/`:write`. Lokalnie ustawia je `bin/configure-keycloak`, na środowiskach
`make configure-keycloak`. Bez `role` EDC 0.17 odpowiada 500, bez kontekstu 401, bez scope'ów 403.

Oferta negocjowana przez v5 musi mieć w polityce co najmniej jedną regułę w `permission` i w
`prohibition` (schemat v5), a polityka w żądaniu musi być identyczna z ofertą – dlatego
`Create Policy` v5 i `Negotiate Contract` v5 używają domyślnie `{ "action": "use" }` w obu listach.
Ofert z pustą polityką nie da się wynegocjować.

### Wywoływanie requestu

1. Rozwiń folder w lewym panelu (np. `Connector`)
2. Wybierz request (np. `Get Asset`)
3. Sprawdź URL i parametry (zmienne środowiska są automatycznie podstawiane)
4. Kliknij **Send** (lub `Cmd/Ctrl + Enter`)
5. Odpowiedź pojawi się w dolnym panelu

### Zmienne w requestach

Requesty używają zmiennych środowiskowych w formacie `{{variableName}}`:

```
POST {{CONNECTOR_URL}}/api/management/v5beta/participants/{{CONNECTOR_CONTEXT_ID}}/assets/request
Authorization: Bearer {{CONNECTOR_BEARER_TOKEN}}
```

Bruno automatycznie podmienia wartości z wybranego środowiska.

## Porady

- **Pre-request Scripts**: niektóre requesty mogą mieć skrypty wykonywane przed wysłaniem
- **Tests**: po otrzymaniu odpowiedzi mogą być uruchamiane testy walidacyjne
- **Sekwencje**: requesty można uruchamiać sekwencyjnie używając funkcji **Run Collection**
- **Dokumentacja**: każdy request może zawierać zakładkę **Docs** z dodatkowym opisem

## Przydatne skróty

- `Cmd/Ctrl + Enter` – wyślij request
- `Cmd/Ctrl + S` – zapisz zmiany
- `Cmd/Ctrl + O` – otwórz kolekcję
- `Cmd/Ctrl + ,` – ustawienia Bruno
