// Run from the generated Web build or ZIP. Never install dependencies, run
// package scripts or overwrite an existing app on the user's behalf.
import {cp, mkdir, readFile, writeFile} from "node:fs/promises";
import {join} from "node:path";

const output = process.argv[2];
const standalone = process.argv[3] === "--standalone";
if (!output || output.startsWith("--") || process.argv.length !== (standalone ? 4 : 3))
  throw new Error("Usage: node create-react.mjs <new directory> [--standalone]");
await mkdir(output);
const src = join(output,"src");
await mkdir(src);
const library = "./glassloom/";
if (standalone) await cp(join(import.meta.dirname,library),join(src,library),{recursive:true});
await cp(join(import.meta.dirname,"react-editor.css"),join(src,"react-editor.css"));
const editor = await readFile(join(import.meta.dirname,"react-editor.tsx"),"utf8");
await writeFile(join(src,"react-editor.tsx"),standalone ? editor : editor
  .replaceAll(library+"react.mjs","@cloakyard/glassloom/react")
  .replaceAll(library+"react-glass.mjs","@cloakyard/glassloom/react-glass")
  .replaceAll(library+"editor.css","@cloakyard/glassloom/editor.css"));
const json = (name,value) => writeFile(join(output,name), JSON.stringify(value,null,2)+"\n");
await json("package.json",{
  name:"glassloom-tone-editor", private:true, type:"module",
  scripts:{dev:"vite",build:"tsc --noEmit && vite build",preview:"vite preview"},
  dependencies:{react:"19","react-dom":"19",...(!standalone && {"@cloakyard/glassloom":"__GLASSLOOM_VERSION__"})},
  devDependencies:{"@types/react":"19","@types/react-dom":"19",typescript:"7",vite:"8"},
});
await json("tsconfig.json",{compilerOptions:{
  target:"ES2023",module:"ESNext",moduleResolution:"bundler",lib:["ES2023","DOM","DOM.Iterable"],
  types:["vite/client"],jsx:"react-jsx",strict:true,verbatimModuleSyntax:true,noEmit:true,
  noUnusedLocals:true,noUnusedParameters:true,erasableSyntaxOnly:true,
},include:["src"]});
await writeFile(join(output,".gitignore"),"node_modules/\ndist/\n");
await writeFile(join(output,"index.html"),`<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
  <title>Tone editor · Glassloom</title>
</head>
<body style="margin:0">
  <div id="root"></div>
  <script type="module" src="./src/main.tsx"></script>
</body>
</html>
`);
await writeFile(join(src,"main.tsx"),`import {StrictMode} from "react";
import {createRoot} from "react-dom/client";
import ToneEditor from "./react-editor";

createRoot(document.getElementById("root")!).render(<StrictMode><ToneEditor /></StrictMode>);
`);
