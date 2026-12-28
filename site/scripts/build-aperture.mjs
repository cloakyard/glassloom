// The offline file and the inspector share the actual Web app, shaders and art.
// No worker, fetch, filesystem permission or local server is required at runtime.
import {readFile, writeFile, mkdir} from "node:fs/promises";
import {dirname, join, resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";

export async function aperture(root) {
  const [js,layout,style,license] = await Promise.all([
    build({
      absWorkingDir:root, entryPoints:["site/src/aperture/app.mjs"], write:false,
      bundle:true, minify:true, format:"iife", target:"es2022",
      loader:{".jpg":"dataurl",".wgsl":"text"},
    }),
    ...["ports/web/layout.css","site/src/aperture/style.css","LICENSE"].map(name=>readFile(join(root,name),"utf8")),
  ]);
  const script = js.outputFiles[0].text;
  const html = `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#07151c">
<title>Aperture · Glassloom</title>
<style>${layout}\n${style}</style>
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
  const {html,script} = await aperture(root);
  const out = join(root,"target/Aperture.html");
  await mkdir(dirname(out),{recursive:true});
  await writeFile(out,html.replace('<script src="./inspect.mjs"></script>',
    () => "<script>"+script.replace(/<\/script/gi,"<\\/script")+"</script>"));
  console.log(out);
}
