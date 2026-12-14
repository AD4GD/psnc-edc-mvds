// Replaces the body of profiles/<name>/framework.md with an introduction and the core text (see README).
// The page is rebuilt, also from webpack's persistent cache, only because of the dependencies it declares.

const fs = require('fs');
const {frameworkPage, profileName, relink} = require('../spec-files');

const FRONT_MATTER = /^---\r?\n[\s\S]*?\r?\n---\r?\n/;
// "](target)" of a link or an image, with a relative target. In-page anchors are kept as they
// are in the core, whose headings the page repeats, and rewritten in the profile.
const CORE_TARGET = /\]\((?![#/]|[a-z][a-z0-9+.-]*:)([^)\s]+)\)/gi;
const PROFILE_TARGET = /\]\((?![/]|[a-z][a-z0-9+.-]*:)([^)\s]+)\)/gi;

function relinkMarkdown(text, pattern, fromFile, toDir) {
  return text.replace(pattern, (_, url) => `](${relink(url, fromFile, toDir)})`);
}

// The core from its first section on; the page's introduction replaces its title and preamble.
function coreBody(core) {
  return core.slice(core.search(/^## /m));
}

// The paragraph under the profile's title: the core version it is based on and its status.
function profileStatus(profile) {
  const afterTitle = profile.slice(profile.search(/^# /m)).replace(/^.*\n/, '');
  return afterTitle.trim().split(/\r?\n\s*\r?\n/)[0];
}

function introduction(name, page) {
  const core = relink('', page.core, page.dir);
  const profile = relink('', page.profile, page.dir);
  return (
    `This page is the [core specification](${core}) with the values of the ` +
    `[${name} profile](${profile}) filled in. The core text is unchanged. Under each paragraph ` +
    `that names a profile parameter, a box shows the value that ${name} sets for it. Values in ` +
    `angle brackets have been set neither by the core nor by ${name}; Annex B lists them.`
  );
}

module.exports = function profileFrameworkLoader(source) {
  const page = frameworkPage(this.resourcePath);
  if (!page) return source;
  this.addDependency(page.core);
  this.addDependency(page.profile);

  if (!fs.existsSync(page.profile)) {
    throw new Error(`${this.resourcePath} is the framework page of ${page.profile}, which does not exist`);
  }
  const core = fs.readFileSync(page.core, 'utf8');
  const profile = fs.readFileSync(page.profile, 'utf8');
  const name = profileName(/^# (.+)$/m.exec(profile)[1]);
  const frontMatter = (FRONT_MATTER.exec(source) || [''])[0];

  return [
    frontMatter,
    introduction(name, page),
    relinkMarkdown(profileStatus(profile), PROFILE_TARGET, page.profile, page.dir),
    relinkMarkdown(coreBody(core), CORE_TARGET, page.core, page.dir),
  ].join('\n\n');
};
