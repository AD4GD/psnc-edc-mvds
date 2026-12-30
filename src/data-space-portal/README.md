# Data Space Portal

The Data Space Portal is the onboarding portal of a data space that applies the PCSS Trust
Framework (PTF, `ptf/spec`). Organisations apply to join and follow their admission, participants
keep their membership up to date, and the governing authority, the issuers and the communities
appointed to register their members do their part of the participation lifecycle (PTF core 3). The
portal holds no data of its own and is the front end of the Data Space Hub.

## Running it

```bash
npm ci
npm run dev
```

With `"useMocks": true` in `public/app.config.json`, which is the setting in the repository, the
portal runs on mocked data and needs neither the hub nor Keycloak. Without the key, as in the
deployed configuration, it calls the hub and signs people in through Keycloak.

## Mock data

The mock (`src/mock`) serves a CEADS-like data space under the CEADS profile 0.2: PCSS as the
central issuer, hosting provider and operator of the shared services, a data sharing initiative
appointed to register its members, among them farmers as natural persons, a suspended participant
with a pending appeal and applications at several stages. All other organisations, people and
domains are fictional. The mock enforces the same rules as the hub (see [API.md](API.md)), so the
pages can be tried end to end.

A bar at the top of every page replaces sign-in:

- **Acting as** switches between the users the data defines: the admission and steering functions
  of the governing authority, the operator of the issuer service, and the contact person of every
  participant and applicant. An application submitted in the portal adds its applicant once the
  email address is confirmed.
- **Profile options** turns delegation (P23), community registration (P26), the admission of
  natural persons (P25), the catalogue service (P27), access authorization and its passing on (P28)
  on and off, to show how the pages follow the profile. A further option sets the public listing of the catalogue (P27), which shows it to
  visitors who are not signed in.
- **Simulate a community registration** sends what a community platform would submit (PTF core
  3.4).
- **Reset data** restores the seed.

The mock keeps its state in the browser's local storage. The mock code is loaded only when
`useMocks` is set, so a deployment against the hub does not ship it.

## Structure

| Path | Content |
| --- | --- |
| `src/api` | the API contract (`types.ts`, `HubApi.ts`), the HTTP client and the data hooks |
| `src/mock` | the mocked hub: seed data, profile and rules |
| `src/auth` | sign-in through Keycloak or the mock user switcher, and the role guards |
| `src/profile` | the profile of the data space, loaded once for all pages |
| `src/pages` | pages per actor: `public`, `applicant`, `participant`, `community`, `issuer`, `authority` |
| `src/components` | shared components and formatting |

The endpoints and the PTF section each one serves are listed in [API.md](API.md).

## Deployment

The image serves the built files with nginx. A deployment mounts `app.config.json`, `logo.png` and
`favicon.png` over the files in the image (see
`deployment/deploy-stateless-tasks/templates/data-space-portal.yaml`). A portal built from this
version needs a hub that serves API v2, so it is deployed with `useMocks` off only once the hub
implements it.

## Maps

The location filter of the catalogue and the area of an offering are drawn with Leaflet on raster
tiles. Leaflet is loaded only when a map is first shown. The `map` block of `app.config.json` sets
the tiles and the initial view:

```json
{
  "map": {
    "tiles": "https://tiles.example.org/{z}/{x}/{y}.png",
    "attribution": "&copy; <a href=\"https://www.openstreetmap.org/copyright\">OpenStreetMap</a> contributors",
    "view": [14.1, 49.0, 24.2, 54.9]
  }
}
```

| Field | Meaning |
| --- | --- |
| `tiles` | the URL template of the tile server; by default the OpenStreetMap tile servers, `https://tile.openstreetmap.org/{z}/{x}/{y}.png` |
| `attribution` | the credit shown on the map, in HTML; by default the OpenStreetMap credit |
| `view` | the extent shown first, `[west, south, east, north]` in degrees; by default Europe |

The viewer's browser loads the tiles directly from the tile server. The OpenStreetMap tile servers
are intended for light use and require the attribution under their tile usage policy, so a data
space with regular traffic configures its own tile server or that of a provider it has an agreement
with.

## Branding

One image serves every data space, and the look comes from configuration. The default is the
PCSS brand, which follows the visual style of pcss.pl: the PCSS logo, Open Sans, #0067A4 for
headings and buttons, pill-shaped buttons, a dark rounded banner on the home page and a light grey
footer. Tables, status chips and callouts follow the PCSS Trust Framework site. The `brand` block of
`public/app.config.json` selects another brand and overrides any of its fields:

```json
{
  "apiBaseUrl": "...",
  "brand": {
    "id": "ceads",
    "scheme": "ceads",
    "logo": "/logo.png",
    "colors": { "primary": "#2b7a3b" },
    "landingHtml": "/brand/ceads/landing.html"
  }
}
```

| Field | Meaning |
| --- | --- |
| `id` | the brand preset in `public/brand/<id>/brand.json`: `pcss` (default), `ceads`, `sage` |
| `scheme` | the colour scheme, defined in `src/config/brand.ts`: `pcss`, `ceads`, `sage` |
| `colors` | single colour tokens over the scheme: `primary`, `primaryHover`, `primarySoft`, `onPrimary`, `link`, `heading`, `text`, `muted`, `background`, `surface`, `surfaceAlt`, `border`, `hero` (the dark banner of the home page) |
| `logo`, `logoShape` | the logo in the top bar; `wordmark` is a wide logo that carries the name, `mark` a square emblem shown next to `name` |
| `dataSpaceLogo` | the logo of the data space, shown in white in the home page masthead, in one row with the first element of the landing HTML (its title); the `pcss` preset uses the PCSS emblem |
| `name`, `subtitle`, `documentTitle`, `favicon` | the texts of the top bar and the browser tab, and the tab icon |
| `landingHtml` | the HTML shown at the top of the home page (see below) |

The deployment mounts `logo.png` and `favicon.png` at the root; a brand uses them when
`"logo": "/logo.png"` and `"favicon": "/favicon.png"` are set. `applyBrand` writes the colours
into the CSS variables of `src/styles/base.css`, which every page uses. With mock data, the
**Brand** list in the mock bar switches between the presets.

The PCSS logo (`public/brand/pcss/logo.svg`) is the official file from pcss.pl, which exists in
Polish only; `mark.svg` is the same drawing cropped to the emblem and serves as the favicon.

To add a data space, create `public/brand/<id>/` with `brand.json`, the logo, the favicon and
`landing.html`, add a scheme to `SCHEMES` in `src/config/brand.ts` if none fits, and set
`"brand": { "id": "<id>" }` in its configuration. The connector dashboard (`src/data-dashboard`)
uses the same ids for its own branding.

### Landing page

The home page shows the HTML at `landingHtml`. The part before a `<!-- more -->` line fills the
masthead, the dark banner of the brand colour next to the figures of the data space; the part after it follows below,
above the admission procedure. Each preset ships one (`public/brand/<id>/landing.html`), and a
deployment can point `landingHtml` at its own file. `{{dataSpaceName}}`, `{{dataSpaceId}}` and `{{profileVersion}}` are replaced with
the values of the profile. The HTML is reduced to markup before it is shown: scripts, `<style>`
elements, forms, frames and event handlers are removed. Links that start with `/` stay inside the
portal. Signed-in users do not see what is meant for outsiders: elements with the class
`lp-visitors` and links to `/apply` are removed for them, and the admission procedure is hidden.

The masthead holds a heading, a lead paragraph and the calls to action; the part below is a panel
of columns with a line icon before each heading. The classes are in
`src/styles/landing.css`: `lp-title`, `lp-lead` and `lp-actions` for the masthead; `lp-pillars`
with an `h2`, `lp-columns` and an `h3` holding a Material Icons Outlined `span` for the panel;
`lp-links` for a list of links; and the portal's buttons (`btn btn-primary btn-cta` and
`btn btn-secondary btn-cta` for the calls to action).
