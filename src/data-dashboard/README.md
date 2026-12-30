# Data Dashboard

Data Dashboard is a modified version of the
EDC Data Dashboard (https://github.com/eclipse-edc/DataDashboard).
It acts as a frontend application of the edc-connector component.

## Project
The data dashboard project is a SPA based on the Angular frontend framework.

## Run locally
`npm start`

## Paths
- `/introduction` or `/`
- `/browse-catalog` - available offers to negotiate
- `/contracts` - negotiated offers
- `/contract-definitions` - created contract definitions
- `/policies` - defined policies
- `/my-assets` - created assets
- `/transfer-history` - transfer history

## Modifications
- Fixed bugs
- Minor UI changes
- Updated `think-it-labs/edc-connector-client` library version
- Policies: conditions as form fields (location, purpose, time, on iSHARE role and legal adherence), other rules under Advanced
- Added static headers (data transfer)
- Added query parameters (data transfer)
- Added more information on entities (baseUrl, etc.)

## Branding

One image serves every data space; the look comes from configuration. `assets/config/app.config.json`
selects a brand:

```json
{ "theme": "theme-2", "brand": { "id": "sage" } }
```

The brand's defaults live in the image, in `src/assets/brand/<id>/brand.json` next to its logo and
hero image (`sage`, `ceads`). Any field set in the `brand` block of `app.config.json` overrides the
default, for example `"landing": { "links": { "onboarding": { "label": "Onboarding", "url": "https://..." } } }`.
Without a `brand` the dashboard is the stock one, with the "Getting Started" page behind the login.

A brand with a `landing` block gets a public landing page at `/` (and drops "Getting Started" from
the menu). `logoShape` is `mark` (square emblem plus the name) or `wordmark` (a wide logo that
carries the name). The colours come from the `.brand-<id>` block in `src/styles.scss`.

To add a data space: create `src/assets/brand/<id>/` with `brand.json` and the images, add a
`.brand-<id>` palette to `styles.scss`, and set `"brand": { "id": "<id>" }` in its config.
