// Manual acceptance check for a built 0.3 documentation preview. No network or browser.
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { parse, TEXT_NODE } from "ultrahtml";

const origin = "https://glassloom.cloakyard.com";
const platforms = ["macOS", "Windows", "Linux", "Web"];
const webCommand = /\bnode ports\/web\/build\.mjs\b|(?:^|\s)-m http\.server\b|\bnpm run (?:dev|build)\b|\bnpm install @cloakyard\/glassloom(?:\s|$)/;
const desktopCommand = /\bscripts\/install\b|\bcargo (?:run|check|build)\b/;
// Match the product or a release instruction. GPUI 0.2.2 and spring values are valid.
const obsolete = [
  /\bglassloom(?:[ -]web)?[\s@=-]+v?0\.2\b|\bglassloom\s*=\s*(?:\{[^}]*?version\s*=\s*)?["'][=~^]?0\.2\b/i,
  /\b0\.2(?:\.0)?\s+(?:source|starter|upgrade|release|zip|guide|setup|consumer|profiles?|calibration|app|slider)\b/i,
  /\b(?:published|since|upgrade to|profiles between)\s+0\.2\b/i,
  /\b(?:glassloom|upgrade-to|try|in-the|between)-02\b/i,
  /\b(?:release\/|glassloom\/(?:tree|blob|releases\/(?:download|tag))\/v|--branch\s+v)0\.2\.0\b/i,
  /\/docs\/install-from-cratesio\b|\/source\/registry-slider\.rs\.txt/i,
  /(?:docs\.rs\/(?:crate\/)?glassloom|crates\.io\/crates\/glassloom)(?:\/(?:latest|0\.2)\b|\/?(?:$|[?#]))/i,
  /\bcargo\s+add\b(?![^\n]*--(?:path|git)\b)[^\n]*?\s+glassloom(?=[@\s]|$)/i,
];

function decode(value) {
  return value.replace(/&#(x[\da-f]+|\d+);/gi, (_, n) => String.fromCodePoint(
    /^x/i.test(n) ? parseInt(n.slice(1), 16) : Number(n)))
    .replaceAll("&quot;", '"').replaceAll("&apos;", "'").replaceAll("&nbsp;", " ")
    .replaceAll("&amp;", "&").replaceAll("\x7f", "\n");
}

const route = path => path.replace(/\/index\.html$/, "/").replace(/\/$/, "") || "/";

function inspect(html, report) {
  const links = [], sections = [];
  const seen = new Set();
  function check(value, where) {
    // Show the first example per channel per page, so shared navigation
    // does not drown out copy-button or link errors in the same document.
    if (seen.has(where)) return;
    for (const pattern of obsolete) {
      const hit = pattern.exec(value);
      if (!hit) continue;
      seen.add(where);
      report(`${where} contains ${JSON.stringify(hit[0].slice(0, 80))}`);
      break;
    }
  }
  function walk(node, main = false, parentID, hidden = false) {
    if (node.type === TEXT_NODE) return decode(node.value);
    const { name, attributes: a = {} } = node;
    if (!node.children || ["script", "style", "template", "svg"].includes(name)) return "";
    for (const key of ["href", "src", "poster", "aria-label", "alt", "data-code", "content"]) {
      if (a[key]) check(decode(a[key]), key);
    }
    const section = ["section", "article", "main"].includes(name) ? a.id : parentID;
    hidden ||= "hidden" in a || "inert" in a || a["aria-hidden"] === "true";
    const body = node.children.map(child => walk(child, main || name === "main", section, hidden)).join("");
    const label = body.replace(/\s+/g, " ").trim();
    if (hidden) return body;
    if (main && name === "a" && a.href) {
      links.push({ label: a["aria-label"] || label, href: decode(a.href) });
    }
    if (/^h[1-6]$/.test(name)) {
      sections.push({ ids: [a.id, section], label, level: Number(name[1]), commands: [] });
    }
    if (name === "pre" && sections.length) sections.at(-1).commands.push(label);
    return /^(?:h[1-6]|li|p|pre|div|tr|section|nav|a)$/.test(name) ? "\n" + body + "\n" : body;
  }
  check(walk(parse(html)).replace(/[ \t]+/g, " "), "text");
  return { links, sections };
}

// Accept either a dedicated page or a heading within a longer guide. A command
// under the next sibling heading cannot satisfy an empty setup section.
function setup(link, pages, name, platform) {
  const url = URL.parse(link.href, origin + "/docs/");
  if (!url || url.origin !== origin) return false;
  const page = pages.get(route(url.pathname));
  if (!page) return false;
  let id;
  try { id = decodeURIComponent(url.hash.slice(1)); } catch { return false; }
  const start = page.sections.findIndex(h => id ? h.ids.includes(id) : h.level === 1);
  if (start < 0 || !platform.test(page.sections[start].label)) return false;
  const command = name === "Web" ? webCommand : desktopCommand;
  for (let i = start; i < page.sections.length; i++) {
    const heading = page.sections[i];
    if (i > start && heading.level <= page.sections[start].level) break;
    if (heading.commands.some(c => command.test(c))) return true;
  }
  return false;
}

export function auditPages(entries) {
  const pages = new Map(), issues = [], setups = [];
  for (const [path, html] of entries) {
    pages.set(route(path), inspect(html, message => issues.push({ path, message })));
  }
  for (const name of platforms) {
    const platform = new RegExp(`\\b${name}\\b`, "i");
    const links = (pages.get("/docs")?.links ?? []).filter(l => platform.test(l.label));
    const match = links.find(l => setup(l, pages, name, platform));
    if (match) setups.push(name);
    else issues.push({ path: "/docs/", message: `${name} needs a link to a named setup section with a runnable command` });
  }
  return { issues, setups, pages: pages.size };
}

if (import.meta.main) {
  const dir = process.argv[2] || fileURLToPath(new URL("../dist", import.meta.url));
  const files = readdirSync(dir, { recursive: true }).filter(p => p.endsWith(".html")).sort();
  const audit = auditPages(files.map(file => ["/" + file.replaceAll("\\", "/"), readFileSync(join(dir, file), "utf8")]));
  const affected = new Set(audit.issues.map(issue => issue.path));
  console.log(`${audit.pages} pages, ${audit.setups.length}/4 platform setups, ${affected.size} pages with findings`);
  const groups = new Map();
  for (const { path, message } of audit.issues) {
    if (!groups.has(message)) groups.set(message, []);
    groups.get(message).push(path);
  }
  for (const [message, paths] of groups) {
    console.error(`${message} in ${paths[0]}` + (paths.length > 1 ? ` and ${paths.length - 1} more` : ""));
  }
  if (audit.issues.length) process.exitCode = 1;
}
