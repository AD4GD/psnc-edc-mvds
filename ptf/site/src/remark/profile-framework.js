// Fills a profile's values into its framework page, and links the profile page to it (see README).
// Runs before Docusaurus's own remark plugins, so the links it adds are resolved and checked like any other.

const fs = require('fs');
const path = require('path');
const {frameworkPage, frameworkPageOf, plainText, profileName, relink, slug} = require('../spec-files');

const PARAM = /\bP(\d{1,2})\b/g;
const PLACEHOLDER = /^<([^<>]+)>$/;
const PARAMETER_TABLE = ['#', 'Parameter', 'Core section', 'Required', 'Default'];
const VALUE_TABLE = ['Value', 'Unit', 'Used in'];

function text(value) {
  return {type: 'text', value};
}

function element(type, tagName, className, children, properties) {
  return {type, data: {hName: tagName, hProperties: {className, ...properties}}, children};
}

function paragraph(children, className) {
  const node = {type: 'paragraph', children};
  if (className) node.data = {hProperties: {className: [className]}};
  return node;
}

function hasContent(nodes) {
  return nodes.some((node) => node.type !== 'text' || node.value.trim());
}

function visit(node, fn) {
  fn(node);
  (node.children || []).forEach((child) => visit(child, fn));
}

function isTable(node, header) {
  if (node.type !== 'table') return false;
  const cells = node.children[0].children.map((cell) => plainText(cell).trim());
  return header.every((label, i) => cells[i] === label);
}

// The blocks under a heading, up to the next heading of the same or a higher level.
function section(tree, anchor) {
  const start = tree.children.findIndex((node) => node.type === 'heading' && slug(plainText(node)) === anchor);
  if (start < 0) return [];
  const depth = tree.children[start].depth;
  const end = tree.children.findIndex((node, i) => i > start && node.type === 'heading' && node.depth <= depth);
  return tree.children.slice(start + 1, end < 0 ? undefined : end);
}

function tableRows(blocks) {
  const table = blocks.find((node) => node.type === 'table');
  return table ? table.children.slice(1) : [];
}

function readProfile(processor, page) {
  const tree = processor.parse(fs.readFileSync(page.profile, 'utf8'));
  visit(tree, (node) => {
    if (typeof node.url === 'string') node.url = relink(node.url, page.profile, page.dir);
  });
  const title = tree.children.find((node) => node.type === 'heading' && node.depth === 1);

  const values = new Map();
  visit(tree, (node) => {
    if (node.type !== 'tableRow' || node.children.length < 3) return;
    const match = /^P(\d+)$/.exec(plainText(node.children[0]).trim());
    if (match && hasContent(node.children[2].children)) values.set(match[1], node.children[2].children);
  });

  const openDecisions = new Map();
  for (const [number, params, decision] of tableRows(section(tree, 'open-decisions')).map((row) => row.children)) {
    for (const [, param] of plainText(params).matchAll(PARAM)) {
      if (!openDecisions.has(param)) openDecisions.set(param, []);
      openDecisions.get(param).push({number: plainText(number).trim(), nodes: decision.children});
    }
  }

  const stricterValues = new Map();
  for (const [name, value] of tableRows(section(tree, 'stricter-values')).map((row) => row.children)) {
    const match = PLACEHOLDER.exec(plainText(name).trim());
    if (match && hasContent(value.children)) stricterValues.set(match[1], value.children);
  }

  return {
    name: profileName(plainText(title)),
    tree,
    values,
    openDecisions,
    stricterValues,
    openDecisionsUrl: relink('#open-decisions', page.profile, page.dir),
  };
}

// The parameters as core 14.1 defines them, read from the page, which holds the core text.
function readParameters(tree) {
  const params = new Map();
  for (const table of tree.children.filter((node) => isTable(node, PARAMETER_TABLE))) {
    for (const [number, name, , required, byDefault] of table.children.slice(1).map((row) => row.children)) {
      const match = /^P(\d+)$/.exec(plainText(number).trim());
      if (!match) continue;
      params.set(match[1], {
        name: plainText(name).trim(),
        required: plainText(required).trim() === 'yes',
        default: byDefault.children,
      });
    }
  }
  return params;
}

// A value that only says "See [Use cases](#use-cases)." stands for that section of the profile.
function pointedSection(value, profile) {
  const links = value.filter((node) => node.type === 'link');
  const prose = value.filter((node) => node.type !== 'link');
  const wording = prose.map(plainText).join('').trim();
  if (links.length !== 1 || prose.some((node) => node.type !== 'text') || !/^See\s*\.?$/.test(wording)) {
    return [];
  }
  const anchor = links[0].url.split('#')[1];
  return anchor ? structuredClone(section(profile.tree, anchor)) : [];
}

function valueBlocks(number, param, profile) {
  const value = profile.values.get(number);
  if (value) {
    return {state: 'is-set', blocks: [paragraph(structuredClone(value)), ...pointedSection(value, profile)]};
  }
  if (hasContent(param.default)) {
    const line = [text(`Not set in ${profile.name}. Core default: `), ...structuredClone(param.default), text('.')];
    return {state: 'is-default', blocks: [paragraph(line)]};
  }
  const line = param.required
    ? `Not set in ${profile.name}, although the core requires it.`
    : `Not set in ${profile.name}.`;
  return {state: param.required ? 'is-missing' : 'is-default', blocks: [paragraph([text(line)])]};
}

function valueBox(number, param, profile) {
  const {state, blocks} = valueBlocks(number, param, profile);
  const head = paragraph([text(`${profile.name} · P${number} ${param.name}`)], 'profile-value-head');
  const openDecisions = (profile.openDecisions.get(number) || []).map((decision) =>
    paragraph(
      [
        {type: 'link', url: profile.openDecisionsUrl, children: [text(`Open decision ${decision.number}`)]},
        text(' '),
        ...structuredClone(decision.nodes),
      ],
      'profile-value-open',
    ),
  );
  return element('profileValue', 'div', ['profile-value', state], [head, ...blocks, ...openDecisions]);
}

function addValueBoxes(tree, params, profile) {
  tree.children = tree.children.flatMap((block) => {
    if (block.type === 'heading' || isTable(block, PARAMETER_TABLE)) return [block];
    const numbers = [...new Set([...plainText(block).matchAll(PARAM)].map((match) => match[1]))];
    const boxes = numbers.filter((n) => params.has(n)).map((n) => valueBox(n, params.get(n), profile));
    return boxes.length ? [block, element('profileValues', 'div', ['profile-values'], boxes)] : [block];
  });
}

function marker(label, state) {
  return [element('profileUnset', 'span', ['profile-unset', state], [text(label)])];
}

function addColumn(table, label, cellOf) {
  const [header, ...rows] = table.children;
  table.data = {hProperties: {className: ['has-profile-values']}};
  table.align.push(null);
  header.children.push({type: 'tableCell', children: [text(label)]});
  for (const row of rows) row.children.push({type: 'tableCell', children: cellOf(row.children)});
}

function parameterCell([number], params, profile) {
  const key = plainText(number).trim().slice(1);
  const value = profile.values.get(key);
  if (value) return structuredClone(value);
  const param = params.get(key);
  if (param.required) return marker('not set', 'is-missing');
  return marker(hasContent(param.default) ? 'default' : 'not set', 'is-default');
}

function stricterValueCell([name], profile) {
  const match = PLACEHOLDER.exec(plainText(name).trim());
  const value = match && profile.stricterValues.get(match[1]);
  return value ? structuredClone(value) : marker('not set', 'is-default');
}

// "**\<name\>**" in the core is a value not set yet; the profile may set it (P13).
function fillStricterValues(node, profile) {
  if (!node.children) return;
  node.children = node.children.map((child) => {
    const match = child.type === 'strong' && PLACEHOLDER.exec(plainText(child).trim());
    const value = match && profile.stricterValues.get(match[1]);
    if (!value) {
      fillStricterValues(child, profile);
      return child;
    }
    return element('profileSetValue', 'span', ['profile-set-value'], structuredClone(value), {
      title: `Set by ${profile.name} (P13)`,
    });
  });
}

// The client and server builds compile each page, so a warning would otherwise show twice.
const warned = new Set();

function warnMissing(params, profile, page) {
  for (const [number, param] of params) {
    const warning = `[ptf] ${path.basename(page.profile)}: required parameter P${number} (${param.name}) has no value`;
    if (param.required && !profile.values.has(number) && !warned.has(warning)) {
      warned.add(warning);
      console.warn(warning);
    }
  }
}

function fillFramework(tree, profile, page) {
  const params = readParameters(tree);
  warnMissing(params, profile, page);
  fillStricterValues(tree, profile);
  addValueBoxes(tree, params, profile);

  const label = `Value in ${profile.name}`;
  for (const block of tree.children) {
    if (isTable(block, PARAMETER_TABLE)) {
      addColumn(block, label, (cells) => parameterCell(cells, params, profile));
    } else if (isTable(block, VALUE_TABLE) && profile.stricterValues.size > 0) {
      addColumn(block, label, (cells) => stricterValueCell(cells, profile));
    }
  }
}

// Under the profile's status line, the paragraph after its title.
function linkFrameworkPage(tree, file) {
  const page = frameworkPageOf(file);
  const titleAt = tree.children.findIndex((node) => node.type === 'heading' && node.depth === 1);
  if (!page || titleAt < 0) return;
  const name = profileName(plainText(tree.children[titleAt]));
  const statusAt = tree.children.findIndex((node, i) => i > titleAt && node.type === 'paragraph');
  const link = {
    type: 'link',
    url: relink('', page, path.dirname(file)),
    children: [text(`Complete framework for ${name}`)],
  };
  const note = paragraph([link, text(': the core specification with these values filled in.')], 'framework-link');
  tree.children.splice((statusAt < 0 ? titleAt : statusAt) + 1, 0, note);
}

module.exports = function profileFramework() {
  const processor = this;
  return (tree, file) => {
    if (!file.path) return;
    const page = frameworkPage(file.path);
    if (page) fillFramework(tree, readProfile(processor, page), page);
    else linkFrameworkPage(tree, file.path);
  };
};
