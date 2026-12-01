// Marks what the spec writes in plain Markdown so the site can style and link it:
// "**Open:** ..." paragraphs, the italic question under a heading, RFC 2119 keywords,
// profile parameters (P1 ... P23), which link to their row in core 14.1, references to core
// sections ("(3.2)", "core 10.4 and 10.6", "sections 3.4 and 13", "Annex A"), which link to the
// section, and values not set yet ("**\<name\>**"), which link to their row in core Annex B.

const fs = require('fs');
const path = require('path');

const CORE = 'core.md';
const TOKENS = /\b(MUST NOT|SHOULD NOT|MUST|SHOULD|MAY)\b|\bP(\d{1,2})\b/g;
const SKIP = new Set(['code', 'inlineCode', 'heading', 'link', 'html']);

const NUM = String.raw`\d{1,2}(?:\.\d{1,2})?`;
const SEPARATOR = String.raw`(?:,\s+|\s+and\s+|\s+or\s+|\s+to\s+)`;
const RUN = `${NUM}(?:${SEPARATOR}${NUM})*`;

// A number right after one of these words is a version, not a section: "TLS 1.2", "ODRL 2.2".
const VERSION_WORD = /\b(TLS|ODRL|DCAT|Model|Protocol|Version|version|Blueprint|Metamodel|Framework)\s+$/;

const coreIndexCache = new Map();

function plainText(node) {
  if (node.type === 'text') return node.value;
  return (node.children || []).map(plainText).join('');
}

// github-slugger's rule, which Docusaurus uses for heading ids.
function slug(text) {
  return text.toLowerCase().replace(/[^\p{L}\p{N}\s_-]/gu, '').replace(/\s/g, '-');
}

function escapeRegExp(text) {
  return text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

// The spec root is the nearest directory with a core.md, so released versions in
// versioned_docs link to their own core.
function findSpecRoot(file) {
  let dir = path.dirname(file);
  while (!fs.existsSync(path.join(dir, CORE))) {
    const parent = path.dirname(dir);
    if (parent === dir) return null;
    dir = parent;
  }
  return dir;
}

function coreIndex(root) {
  const corePath = path.join(root, CORE);
  const mtime = fs.statSync(corePath).mtimeMs;
  const cached = coreIndexCache.get(root);
  if (cached && cached.mtime === mtime) return cached;

  const text = fs.readFileSync(corePath, 'utf8');
  const params = new Map();
  for (const m of text.matchAll(/^\| P(\d+) \| ([^|]+?) \|/gm)) params.set(m[1], m[2].trim());

  // Placeholders listed in Annex B, written "| \<name\> | unit | used in |".
  const values = new Set();
  for (const m of text.matchAll(/^\| \\<([^>|]+)\\> \|/gm)) values.add(m[1]);

  // Numbered sections are keyed by number, unnumbered ones (the introduction, the layer parts,
  // the annexes) by title.
  const sections = new Map();
  const titles = new Map();
  for (const m of text.matchAll(/^#{2,4} (.+)$/gm)) {
    const number = /^(\d+(?:\.\d+)?)\.? /.exec(m[1]);
    const key = number ? number[1] : m[1];
    sections.set(key, slug(m[1]));
    titles.set(key, m[1]);
  }

  const named = [...sections.keys()]
    .filter((key) => !/^\d/.test(key))
    .sort((a, b) => b.length - a.length)
    .map((title) => escapeRegExp(title).replace(/ /g, '\\s+'));
  const references = new RegExp(
    String.raw`\b(core|[Ss]ections?)(\s+)(${RUN})` +
      String.raw`|\b(core)(,\s+|\s+\()(${named.join('|')})` +
      String.raw`|\b(Annex [A-Z])\b` +
      String.raw`|(?<![\w.])(\d{1,2}\.\d{1,2})(?!\w|\.\d)`,
    'g',
  );

  const annexes = new Map();
  for (const key of sections.keys()) {
    const annex = /^Annex ([A-Z])\b/.exec(key);
    if (annex) annexes.set(`Annex ${annex[1]}`, key);
  }
  const index = {mtime, params, values, sections, titles, references, annexes};
  coreIndexCache.set(root, index);
  return index;
}

// Links are relative to the page route, not the file, so they work in every version.
function fileContext(file) {
  const root = file.path ? findSpecRoot(file.path) : null;
  if (!root) return null;
  const rel = path.relative(root, file.path);
  const isCore = rel === CORE;
  const depth = rel.split(path.sep).length - 1;
  return {index: coreIndex(root), isCore, coreUrl: isCore ? '' : '../'.repeat(depth) + 'core'};
}

function addClass(node, className) {
  const hProperties = {...(node.data && node.data.hProperties), className: [className]};
  node.data = {...node.data, hProperties};
}

function text(value) {
  return {type: 'text', value};
}

function link(url, label, title, hProperties) {
  return {type: 'link', url, title, data: {hProperties}, children: [text(label)]};
}

function sectionLink(key, label, ctx) {
  const id = ctx.index.sections.get(key);
  if (!id) return null;
  return link(`${ctx.coreUrl}#${id}`, label, ctx.index.titles.get(key));
}

function keywordNode(word) {
  return {
    type: 'rfcKeyword',
    data: {hName: 'span', hProperties: {className: ['rfc-kw']}},
    children: [text(word)],
  };
}

// "**\<name\>**" marks a value that is not set yet. Core values link to their row in core Annex B,
// values of a profile to the profile's own open decisions.
const OPEN_VALUE = /^<([^<>]+)>$/;

function isOpenValue(node, ctx) {
  return ctx && node.type === 'strong' && OPEN_VALUE.test(plainText(node).trim());
}

function openValueNode(node, ctx) {
  const label = plainText(node).trim();
  const name = OPEN_VALUE.exec(label)[1];
  const inCore = ctx.index.values.has(name);
  const url = inCore ? `${ctx.coreUrl}#value-${slug(name)}` : '#open-decisions';
  const title = inCore ? 'Not set yet (core Annex B)' : 'Not set yet (open decisions)';
  return link(url, label, title, {className: ['open-value']});
}

// A row of core Annex B: \<name\> | unit | used in. Its first cell becomes the anchor.
function markValueRow(row) {
  if (row.children.length !== 3) return;
  const [nameCell] = row.children;
  const label = plainText(nameCell).trim();
  const match = OPEN_VALUE.exec(label);
  if (!match) return;
  const id = `value-${slug(match[1])}`;
  nameCell.children = [link(`#${id}`, label, 'Not set yet', {id, className: ['open-value', 'open-value-def']})];
}

function parameterNode(number, ctx) {
  const name = ctx && ctx.index.params.get(number);
  if (!name) return null;
  return link(`${ctx.coreUrl}#p${number}`, `P${number}`, `P${number}: ${name}`, {
    className: ['param-ref'],
  });
}

// "10.4 and 10.6" -> link, text, link. Returns null when no number is a known section.
function linkRun(run, ctx) {
  const parts = [];
  let linked = false;
  for (const piece of run.split(new RegExp(`(${SEPARATOR})`))) {
    const node = /^\d/.test(piece) ? sectionLink(piece, piece, ctx) : null;
    if (node) linked = true;
    parts.push(node || text(piece));
  }
  return linked ? parts : null;
}

function referenceNodes(match, value, ctx) {
  const [, word, space, run, coreWord, joiner, title, annex, bare] = match;
  if (word) {
    const parts = linkRun(run, ctx);
    return parts && [text(word + space), ...parts];
  }
  if (title) {
    const key = [...ctx.index.sections.keys()].find((k) => k.replace(/\s+/g, ' ') === title.replace(/\s+/g, ' '));
    const node = key && sectionLink(key, title, ctx);
    return node && [text(coreWord + joiner), node];
  }
  if (annex) {
    const key = ctx.index.annexes.get(annex);
    const node = key && sectionLink(key, annex, ctx);
    return node && [node];
  }
  if (bare && ctx.isCore && !VERSION_WORD.test(value.slice(0, match.index))) {
    const node = sectionLink(bare, bare, ctx);
    return node && [node];
  }
  return null;
}

function splitReferences(value, ctx) {
  if (!ctx) return null;
  const parts = [];
  let last = 0;
  for (const match of value.matchAll(ctx.index.references)) {
    const nodes = referenceNodes(match, value, ctx);
    if (!nodes) continue;
    if (match.index > last) parts.push(text(value.slice(last, match.index)));
    parts.push(...nodes);
    last = match.index + match[0].length;
  }
  if (parts.length === 0) return null;
  if (last < value.length) parts.push(text(value.slice(last)));
  return parts;
}

function splitTokens(value, ctx) {
  const parts = [];
  let last = 0;
  for (const match of value.matchAll(TOKENS)) {
    const node = match[1] ? keywordNode(match[1]) : parameterNode(match[2], ctx);
    if (!node) continue;
    if (match.index > last) parts.push(text(value.slice(last, match.index)));
    parts.push(node);
    last = match.index + match[0].length;
  }
  if (parts.length === 0) return null;
  if (last < value.length) parts.push(text(value.slice(last)));
  return parts;
}

function annotateText(node, ctx) {
  const pieces = splitReferences(node.value, ctx) || [node];
  return pieces.flatMap((piece) => (piece.type === 'text' && splitTokens(piece.value, ctx)) || [piece]);
}

function linkSections(value, ctx) {
  const named = ctx.index.sections.get(value.trim());
  if (named) return [link(`#${named}`, value.trim())];

  const parts = [];
  let last = 0;
  for (const match of value.matchAll(/\d+(?:\.\d+)?/g)) {
    const id = ctx.index.sections.get(match[0]);
    if (!id) continue;
    if (match.index > last) parts.push(text(value.slice(last, match.index)));
    parts.push(link(`#${id}`, match[0], ctx.index.titles.get(match[0])));
    last = match.index + match[0].length;
  }
  if (last < value.length) parts.push(text(value.slice(last)));
  return parts;
}

// A row of the parameter tables in core 14.1: # | Parameter | Core section | Required | Default.
function markParameterRow(row, ctx) {
  if (row.children.length !== 5) return;
  const [numberCell, , sectionCell] = row.children;
  const match = /^P(\d+)$/.exec(plainText(numberCell).trim());
  const name = match && ctx.index.params.get(match[1]);
  if (!name) return;

  const number = match[1];
  numberCell.children = [
    link(`#p${number}`, `P${number}`, `P${number}: ${name}`, {
      id: `p${number}`,
      className: ['param-def'],
    }),
  ];
  sectionCell.children = linkSections(plainText(sectionCell), ctx);
}

function isOpenDecision(paragraph) {
  const first = paragraph.children[0];
  return first && first.type === 'strong' && plainText(first).trim() === 'Open:';
}

function isQuestion(paragraph) {
  const [only, ...rest] = paragraph.children;
  return rest.length === 0 && only.type === 'emphasis' && plainText(only).trim().endsWith('?');
}

function walk(node, ctx) {
  if (!node.children || SKIP.has(node.type)) return;
  if (node.type === 'tableRow' && ctx && ctx.isCore) {
    markParameterRow(node, ctx);
    markValueRow(node);
  }

  const next = [];
  let previous = null;
  for (const child of node.children) {
    if (child.type === 'paragraph') {
      if (isOpenDecision(child)) addClass(child, 'open-decision');
      else if (previous && previous.type === 'heading' && isQuestion(child)) {
        addClass(child, 'section-question');
      }
    }

    if (child.type === 'text') {
      next.push(...annotateText(child, ctx));
    } else if (isOpenValue(child, ctx)) {
      next.push(openValueNode(child, ctx));
    } else {
      walk(child, ctx);
      next.push(child);
    }
    previous = child;
  }
  node.children = next;
}

module.exports = function specAnnotations() {
  return (tree, file) => walk(tree, fileContext(file));
};
