// Build one offline example from the same public controls that apps use.
import {readFile,mkdir,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";

const root = fileURLToPath(new URL("../../",import.meta.url));
const source = file => readFile(join(root,file),"utf8");
const [html,layout,editor,license,bundle] = await Promise.all([
  source("site/src/luminance/index.html"),source("ports/web/layout.css"),source("ports/web/editor.css"),source("LICENSE"),
  build({absWorkingDir:root,entryPoints:["site/src/luminance/app.mjs"],bundle:true,
    format:"iife",minify:true,target:"es2022",write:false,loader:{".jpg":"dataurl",".wgsl":"text"}}),
]);
const script = bundle.outputFiles[0].text.replace(/<\/script/gi,"<\\/script");
await mkdir(join(root,"target"),{recursive:true});
await writeFile(join(root,"target/Adaptive Glass.html"),html
  .replace("/* Glassloom */",()=>layout+"\n"+editor)
  .replace('<script type="module" src="./app.mjs"></script>',()=>"<!-- "+license+" -->\n<script>"+script+"</script>"));
