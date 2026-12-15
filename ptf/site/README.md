# PTF site

A [Docusaurus](https://docusaurus.io) site that shows the Markdown documents in `../spec`. It holds no
content of its own: edit the files in `../spec` and the pages follow.

Needs Node 18 or later.

```bash
npm install
npm start
```

Then open http://localhost:3100. The page reloads when a file in `../spec` changes.

`npm run build` writes a static site to `build/` and fails on a broken link between the documents.
`PTF_SITE_URL` sets the public address written into the pages and the sitemap.

## Complete framework of a profile

A profile only sets the parameters of the core, so reading it means keeping the core open next to
it. The complete framework page of a profile, such as `/profiles/ceads/framework`, shows the core
text with the profile's values filled in:

- under each paragraph, list or table that names a parameter (P1 ... P26), a box shows the value the
  profile sets, the core default when it sets none, or that a required value is missing (the build
  warns about it too), with the profile's open decisions on that parameter
- a value that only says "See [Use cases](#use-cases)." brings that section of the profile into the
  box
- the parameter tables of core 14.1 get a column with the profile's values
- the core placeholders (**\<name\>**, core Annex B) that the profile sets in its "Stricter values"
  section (P13, see the profile template) show the profile's value; the others stay marked as not
  set

To add the page for a profile `profiles/<name>.md`, create `profiles/<name>/framework.md` with only
a `title` in its front matter and a sentence for readers of the repository (copy
`profiles/ceads/framework.md`), and add it to `sidebars.js` under the profile. The profile page then
links to it.

How it works: `src/profile-framework/loader.js` replaces the body of `framework.md` with an
introduction and the core text, and declares `core.md` and the profile as dependencies so the page
is rebuilt when either changes. `src/remark/profile-framework.js` then adds the profile's values.
It runs before Docusaurus's own remark plugins, so the links it copies from the profile are resolved
and checked like any other. The search index leaves the framework pages out, as they repeat the
core.

## Image and deployment

The pipeline builds the site as the `ptf-site` image (`docker/ptf-site`), which serves it with nginx
on port 8080. The psnc data space on bst2 deploys it as the `ptfsite` component at
https://trust-framework-dcp-data-space.apps.bst2.paas.psnc.pl.

## Versions

The site shows `../spec` as the version being worked on, at the root of the site. Its label, for
example "Version 0.2", is set in `docusaurus.config.js` (`versions.current.label`) and appears only
in the dropdown in the top bar, not on the pages. To freeze a version when it is released:

```bash
npm run release-version -- 0.2
```

This copies the current documents into `versioned_docs/`, adds the version to the dropdown under
`/0.2/`, and leaves `../spec` as the next version. Then raise `versions.current.label`, and add the
frozen version to `versions` with its label and `badge: false`, as for 0.1.

Docusaurus is pinned to 3.8.1, the last release that runs on Node 18; later releases need Node 20.
