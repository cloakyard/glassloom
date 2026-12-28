// The offline file and the inspector share the actual Web app, shaders and art.
// No worker, fetch, filesystem permission or local server is required at runtime.
import {readFile, writeFile, mkdir} from "node:fs/promises";
import {dirname, join, resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {parseArgs} from "node:util";
import {build} from "esbuild";

export async function aperture(root) {
  const [js,layout,editor,style,license] = await Promise.all([
    build({
      absWorkingDir:root, entryPoints:["site/src/aperture/app.mjs"], write:false,
      bundle:true, minify:true, format:"iife", target:"es2022",
      loader:{".jpg":"dataurl",".wgsl":"text"},
    }),
    ...["ports/web/layout.css","ports/web/editor.css","site/src/aperture/style.css","LICENSE"].map(name=>readFile(join(root,name),"utf8")),
  ]);
  const script = js.outputFiles[0].text;
  const html = `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#07151c">
<title>Aperture · Glassloom</title>
<style>${layout}\n${editor}\n${style}</style>
</head>
<body>
<main id="aperture"><noscript>Enable JavaScript to move the lens.</noscript></main>
<!-- ${license} -->
<script src="./inspect.mjs"></script>
</body>
</html>`;
  return {html,script};
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const root = fileURLToPath(new URL("../../",import.meta.url));
  const {values:{surf,output}} = parseArgs({options:{surf:{type:"string"},output:{type:"string"}}});
  if (surf && !output) throw Error("Use --output to keep the film build separate from Aperture.html");
  const {html,script} = await aperture(root);
  const out = output ? resolve(output) : join(root,"target/Aperture.html");
  if (surf && out === resolve(surf)) throw Error("Choose a different output path from the input movie");
  const movie = surf ? '<video id="whitewater" aria-hidden="true" hidden playsinline muted loop src="data:video/mp4;base64,' +
    await readFile(surf,"base64") + '"></video>\n' : "";
  await mkdir(dirname(out),{recursive:true});
  await writeFile(out,html.replace('<script src="./inspect.mjs"></script>',
    () => movie+"<script>"+script.replace(/<\/script/gi,"<\\/script")+"</script>"));
  console.log(out);
}
