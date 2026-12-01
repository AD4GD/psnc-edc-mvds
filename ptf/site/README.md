# PTF site

A [Docusaurus](https://docusaurus.io) site that shows the Markdown drafts in `../spec`. It holds no
content of its own: edit the files in `../spec` and the pages follow.

Needs Node 18 or later.

```bash
npm install
npm start
```

Then open http://localhost:3100. The page reloads when a file in `../spec` changes.

`npm run build` writes a static site to `build/` and fails on a broken link between the documents.

## Versions

The site shows `../spec` as the version being worked on; its label is set in
`docusaurus.config.js` (`versions.current.label`). To freeze a version when it is released:

```bash
npm run release-version -- 0.1
```

This copies the current documents into `versioned_docs/`, adds the version to the dropdown in the
top bar, and leaves `../spec` as the next version. Then raise `versions.current.label`.

Docusaurus is pinned to 3.8.1, the last release that runs on Node 18; later releases need Node 20.
