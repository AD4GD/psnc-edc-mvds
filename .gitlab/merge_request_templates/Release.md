<!-- Ticket: DEM-<number>. Merging this MR publishes a public, irreversible release. -->

## What changes

-

## Before merging

- [ ] Tested on staging with `develop` merged into the branch (fast-forward merge)
- [ ] Release keyword and notes checked by a second person (the "Check release section" job previews them)

## Release

<!--
v: PATCH = drop-in: pull the new images and `up` (fixes, compatible features, docs, EDC patch update)
v: MINOR = the deployer must change something (config, profile, migration); Upgrade notes required
v: MAJOR = new EDC line (0.17 to 0.18, 1.0); Upgrade notes required
Into a release/X.Y.x line (a fix for an older version): PATCH only; name the develop release with the
same fix in the notes.
The version is computed by the pipeline, never write it here. Keep this comment or delete it.
-->

v: PATCH

Upgrade notes:
(required for MINOR and MAJOR: what the deployer must change; delete this line for PATCH)

Description:
Components: `edc-connector`, `data-dashboard` (the src/ directories this MR changes)

Release notes in Markdown.
