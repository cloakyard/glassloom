// Run from the generated Web build or ZIP. Never install dependencies, run
// package scripts or overwrite an existing app on the user's behalf.
import {cp, mkdir, writeFile} from "node:fs/promises";
import {join} from "node:path";

const output = process.argv[2];
if (!output || process.argv.length !== 3) throw new Error("Usage: node create-react.mjs <new directory>");
await mkdir(output);
const src = join(output,"src");
await mkdir(src);
for (const name of ["./glassloom/","react-editor.tsx","react-editor.css"]) {
  await cp(join(import.meta.dirname,name),join(src,name),{recursive:true});
}
const json = (name,value) => writeFile(join(output,name), JSON.stringify(value,null,2)+"\n");
await json("package.json",{
  name:"glassloom-tone-editor", private:true, type:"module",
  scripts:{dev:"vite",build:"tsc --noEmit && vite build",preview:"vite preview"},
  dependencies:{react:"19","react-dom":"19"},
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
