// Build the public Web module first. The demo needs only its portable
// ESM directory, the shared photograph and the product mark.
import {execFileSync} from "node:child_process";
import {cp, mkdir, mkdtemp, readFile, rm, writeFile} from "node:fs/promises";
import {join} from "node:path";
import {tmpdir} from "node:os";
import {fileURLToPath} from "node:url";

const output = process.argv[2];
if (!output) throw Error("Usage: node examples/morph/build.mjs <new-directory>");
const local = file => new URL(file,import.meta.url);
const scratch = await mkdtemp(join(tmpdir(),"glassloom-morph-"));
try {
  const web = join(scratch,"web");
  const version = execFileSync(process.execPath,[fileURLToPath(local("../../ports/web/build.mjs")),web],
    {encoding:"utf8"}).trim();
  await mkdir(output);
  await cp(join(web,version),join(output,version),{recursive:true});
  await cp(local("../../crates/glassloom/examples/fieldwork/river.jpg"),join(output,"river.jpg"));
  await cp(local("../../site/public/brand/glassloom-108.png"),join(output,"glassloom.png"));
  await cp(local("index.html"),join(output,"index.html"));
  const source = await readFile(local("morph.mjs"),"utf8");
  await writeFile(join(output,"morph.mjs"),source.replace("./glassloom/","./"+version+"/"));
  console.log(version,output);
} finally {
  await rm(scratch,{recursive:true,force:true});
}
