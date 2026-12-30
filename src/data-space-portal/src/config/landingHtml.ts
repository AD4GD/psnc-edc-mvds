// The landing HTML is part of the deployment's configuration, so it is trusted like app.config.json.
// It is still reduced to markup: no scripts, event handlers, styles that leak into the portal, or forms.
const REMOVED_ELEMENTS = new Set(["script", "style", "link", "meta", "base", "iframe", "frame", "object", "embed", "form", "input", "button", "select", "textarea"]);
const URL_ATTRIBUTES = new Set(["href", "src", "xlink:href", "action", "formaction", "poster"]);

const forVisitorsOnly = (el: Element) => el.classList.contains("lp-visitors") || (el.tagName === "A" && el.getAttribute("href") === "/apply");

/** For signed-in users it also drops what is meant for outsiders: `.lp-visitors` and links to the application form. */
export function sanitizeLandingHtml(html: string, { signedIn = false } = {}): string {
  const doc = new DOMParser().parseFromString(html, "text/html");
  for (const el of [...doc.body.querySelectorAll("*")]) {
    if (REMOVED_ELEMENTS.has(el.tagName.toLowerCase()) || (signedIn && forVisitorsOnly(el))) {
      el.remove();
      continue;
    }
    for (const attr of [...el.attributes]) {
      const name = attr.name.toLowerCase();
      const value = attr.value.replace(/\s/g, "").toLowerCase();
      if (name.startsWith("on") || (URL_ATTRIBUTES.has(name) && /^(javascript|vbscript|data:text\/html)/.test(value))) {
        el.removeAttribute(attr.name);
      }
    }
    if (el.tagName === "A" && el.getAttribute("target") === "_blank") el.setAttribute("rel", "noopener noreferrer");
  }
  return doc.body.innerHTML;
}

const escapeHtml = (s: string) => s.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

/** Replaces `{{dataSpaceName}}`, `{{dataSpaceId}}` and `{{profileVersion}}`. */
export function fillPlaceholders(html: string, values: Record<string, string>): string {
  return html.replace(/\{\{\s*(\w+)\s*\}\}/g, (match, key: string) => (key in values ? escapeHtml(values[key]) : match));
}
