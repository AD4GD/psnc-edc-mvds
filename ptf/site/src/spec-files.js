// Where the spec documents are, and the helpers the remark plugins and the framework page loader
// share. A profile's framework page is profiles/<name>/framework.md next to profiles/<name>.md.

const fs = require('fs');
const path = require('path');

const CORE = 'core.md';
const FRAMEWORK_PAGE = /[\\/]profiles[\\/]([^\\/]+)[\\/]framework\.md$/;

// The spec root is the nearest directory with a core.md, so released versions in
// versioned_docs use their own core and profiles.
function findSpecRoot(file) {
  let dir = path.dirname(file);
  while (!fs.existsSync(path.join(dir, CORE))) {
    const parent = path.dirname(dir);
    if (parent === dir) return null;
    dir = parent;
  }
  return dir;
}

function frameworkPage(file) {
  const match = FRAMEWORK_PAGE.exec(file);
  const root = match && findSpecRoot(file);
  if (!root) return null;
  const dir = path.dirname(file);
  return {root, dir, slug: match[1], core: path.join(root, CORE), profile: `${dir}.md`};
}

function frameworkPageOf(profileFile) {
  const page = path.join(profileFile.replace(/\.md$/, ''), 'framework.md');
  return fs.existsSync(page) ? page : null;
}

// "PTF profile: CEADS" -> "CEADS"
function profileName(title) {
  return title.replace(/^PTF profile:\s*/, '').trim();
}

// A link target written in fromFile, rewritten for a document in toDir. "#x" points into fromFile.
function relink(url, fromFile, toDir) {
  if (/^(\/|[a-z][a-z0-9+.-]*:)/i.test(url)) return url;
  const hashAt = url.indexOf('#');
  const target = hashAt < 0 ? url : url.slice(0, hashAt);
  const hash = hashAt < 0 ? '' : url.slice(hashAt);
  const file = target ? path.resolve(path.dirname(fromFile), target) : fromFile;
  return path.relative(toDir, file).split(path.sep).join('/') + hash;
}

function plainText(node) {
  if (node.type === 'text') return node.value;
  return (node.children || []).map(plainText).join('');
}

// github-slugger's rule, which Docusaurus uses for heading ids.
function slug(text) {
  return text.toLowerCase().replace(/[^\p{L}\p{N}\s_-]/gu, '').replace(/\s/g, '-');
}

module.exports = {
  CORE,
  FRAMEWORK_PAGE,
  findSpecRoot,
  frameworkPage,
  frameworkPageOf,
  profileName,
  relink,
  plainText,
  slug,
};
