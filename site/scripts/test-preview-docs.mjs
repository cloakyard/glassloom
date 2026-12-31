import assert from "node:assert/strict";
import test from "node:test";
import { auditPages } from "./check-preview-docs.mjs";

const fixtures = {
  "/docs/index.html": `<main>
    <a href="./desktop/#mac"><span>macOS</span></a>
    <a href="/docs/desktop/#win">Windows setup</a>
    <a href="/docs/linux">Linux</a>
    <a href="https://glassloom.cloakyard.com/docs/browser/">Web</a>
  </main>`,
  "/docs/desktop/index.html": `<h1>Desktop</h1>
    <h2 id="mac">macOS</h2><pre>python3 scripts/install ../glassloom-app</pre>
    <section id="win"><h2>Windows</h2><pre>cargo run --features windows-glass</pre></section>`,
  "/docs/linux/index.html": "<h1>Linux</h1><h2>First run</h2><pre>cargo run</pre>",
  "/docs/browser/index.html": "<h1>Web setup</h1><pre>node ports/web/build.mjs ../preview</pre>",
};
const check = pages => auditPages(Object.entries({...fixtures, ...pages}));

test("accepts separate pages, headings and named sections, and preserves unrelated versions", () => {
  const audit = check({"/guide/index.html": `<p>Glassloom 0.3.0 uses GPUI 0.2.2.</p>
    <a href="/patches/gpui-0.2.2-metal.patch">Metal</a>
    <pre>cargo add image@0.25
    cargo add glassloom --path vendor/glassloom</pre>
    <p>Set spring bounce between 0.2 and 0.3. Width is 0.25 pt.</p>
    <a href="https://github.com/example/library/releases/tag/v0.2.0">Dependency</a>
    <script>const history = "Glassloom 0.2";</script>`});
  assert.deepEqual(audit.issues, []);
  assert.deepEqual(audit.setups, ["macOS", "Windows", "Linux", "Web"]);
});

test("rejects stale release, navigation, command and clipboard references", () => {
  for (const html of [
    "<p>Glassloom <b>0.2</b></p>", "<nav>0.2 source and upgrade</nav>",
    '<a href="/docs/try-glassloom-02/">Start</a>',
    '<a href="https://github.com/cloakyard/glassloom/releases/download/v0.2.0/file">Download</a>',
    '<video poster="/media/glassloom-0.2-poster.webp"></video>',
    "<pre><span>cargo</span> add --package app glassloom</pre>",
    '<button data-code="cd app&#127;cargo add glassloom">Copy</button>',
    '<button data-code="glassloom = &quot;0.2&quot;">Copy</button>',
    '<button data-code="glassloom = { version = &quot;0.2&quot; }">Copy</button>',
    '<a href="https://crates.io/crates/glassloom">Install</a>',
    '<a href="https://docs.rs/glassloom/latest/glassloom/struct.GlassSurface.html">Surface</a>',
  ]) {
    const {issues} = check({"/index.html": html});
    assert.equal(issues[0]?.path, "/index.html", html);
  }
});

test("rejects missing destinations, mismatched platforms and commands in sibling sections", () => {
  for (const href of ["#missing", "#%ff", "./desktop/#win", "../gone/", "https://elsewhere.example/docs/desktop/#mac"]) {
    const {issues} = check({"/docs/index.html": fixtures["/docs/index.html"].replace("./desktop/#mac", href)});
    assert.equal(issues.length, 1);
    assert.match(issues[0].message, /macOS/);
  }
  const {issues} = check({"/docs/desktop/index.html": fixtures["/docs/desktop/index.html"].replace(/<pre>.*?<\/pre>/, "")});
  assert.equal(issues.length, 1);
  assert.match(issues[0].message, /macOS/);
});

test("requires a visible platform entry point and matching setup commands", () => {
  const {issues} = check({
    "/docs/index.html": fixtures["/docs/index.html"].replace("<main>", "<main><div hidden>").replace("</a>", "</a></div>"),
    "/docs/browser/index.html": "<h1>Web</h1><pre>cargo run</pre>",
  });
  assert.deepEqual(issues.map(i => i.message.split(" ")[0]), ["macOS", "Web"]);
});

test("Web setup accepts the scoped package and rejects a lookalike", () => {
  const commands = name => check({
    "/docs/browser/index.html": `<h1>Install Glassloom Web with npm</h1><pre>npm install ${name}</pre>`,
  }).setups;
  assert(commands("@cloakyard/glassloom").includes("Web"));
  assert(!commands("@cloakyard/glassloom-other").includes("Web"));
});
