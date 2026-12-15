// @ts-check

const specAnnotations = require('./src/remark/spec-annotations');
const profileFramework = require('./src/remark/profile-framework');
const profileFrameworkPlugin = require('./src/profile-framework/plugin');

/** @type {import('@docusaurus/types').Config} */
const config = {
  title: 'PCSS Trust Framework',
  tagline: 'A lightweight trust framework for data spaces',
  url: process.env.PTF_SITE_URL || 'http://localhost',
  baseUrl: '/',
  onBrokenLinks: 'throw',
  onBrokenMarkdownLinks: 'throw',
  // The spec is plain Markdown; 'detect' keeps .md files out of the MDX parser,
  // which would reject "<" and "{" in ordinary prose.
  markdown: {format: 'detect'},
  i18n: {defaultLocale: 'en', locales: ['en']},
  presets: [
    [
      'classic',
      /** @type {import('@docusaurus/preset-classic').Options} */
      ({
        docs: {
          path: '../spec',
          routeBasePath: '/',
          sidebarPath: './sidebars.js',
          beforeDefaultRemarkPlugins: [profileFramework],
          remarkPlugins: [specAnnotations],
          // ../spec is the version being worked on. Released versions are snapshots made
          // with "npm run release-version -- <version>" and appear in the navbar dropdown.
          // Without lastVersion, the newest snapshot would take the root and ../spec would move to /next.
          lastVersion: 'current',
          // The navbar dropdown shows the version; badge: false keeps it off the top of every page.
          versions: {
            current: {label: 'Version 0.2', badge: false},
            '0.1': {label: 'Version 0.1', badge: false},
          },
        },
        blog: false,
        theme: {customCss: './src/css/custom.css'},
      }),
    ],
  ],
  plugins: [profileFrameworkPlugin],
  themes: [
    [
      // Builds the search index at build time; no external service. The index exists
      // only in a production build ("npm run build"), not under "npm start".
      require.resolve('@easyops-cn/docusaurus-search-local'),
      {
        docsDir: '../spec',
        docsRouteBasePath: '/',
        indexBlog: false,
        hashed: true,
        highlightSearchTermsOnTargetPage: true,
        // A framework page repeats the core text, which would show every core hit twice.
        // Routes are matched without the leading slash: "profiles/ceads/framework", "0.1/profiles/...".
        ignoreFiles: [/(^|\/)profiles\/[^/]+\/framework$/],
      },
    ],
  ],
  themeConfig:
    /** @type {import('@docusaurus/preset-classic').ThemeConfig} */
    ({
      navbar: {
        title: 'PCSS Trust Framework',
        logo: {
          alt: 'Poznańskie Centrum Superkomputerowo-Sieciowe (PCSS)',
          src: 'img/pcss-logo.png',
        },
        items: [{type: 'docsVersionDropdown', position: 'right'}],
      },
      tableOfContents: {minHeadingLevel: 2, maxHeadingLevel: 3},
      colorMode: {defaultMode: 'light', respectPrefersColorScheme: false},
    }),
};

module.exports = config;
