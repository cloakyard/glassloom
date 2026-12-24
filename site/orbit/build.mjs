// One HTML file, including the shipped shader, controls, album art and music.
// All artwork and sounds are from artwork/film. See its README for credits.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {createHash} from "node:crypto";
import {mkdtemp,readFile,rm,writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {soundtrack} from "./media.mjs";

const root = fileURLToPath(new URL("../../",import.meta.url));
const read = file => readFile(new URL(file,import.meta.url),"utf8");

export async function buildOrbit(destination) {
  const work = await mkdtemp(join(tmpdir(),"orbit-"));
  try {
    const app = join(work,"app");
    const version = execFileSync(process.execPath,[join(root,"ports/web/build.mjs"),app],{encoding:"utf8"}).trim();
    const module = join(app,version);
    const shader = await read("../../shaders/glass.wgsl");
    const digest = createHash("sha256").update(shader).digest("hex").slice(0,16);
    assert.equal(await readFile(join(module,"glass-"+digest+".wgsl"),"utf8"),shader);

    const media = soundtrack();
    const clear = await read("handheld-clear.calibration");
    const regular = await read("handheld-regular.calibration");
    await writeFile(join(app,"glass.mjs"),(await read("glass.mjs")).replaceAll("./glassloom/","./"+version+"/"));
    const entry = (await read("player.mjs")).replaceAll("./glassloom/","./"+version+"/");
    const {outputFiles:[script]} = await build({stdin:{contents:entry,resolveDir:app},bundle:true,
      format:"iife",minify:true,write:false,define:{"import.meta.url":"location.href"}});
    const styles = await Promise.all(["layout.css","editor.css"].map(name=>readFile(join(module,name),"utf8")));
    const license = await readFile(join(module,"LICENSE"),"utf8");
    const css = await read("player.css");
    const body = await read("player.html");
    const html = body.replace("<!-- styles -->",()=>"<style>"+styles.join("\n")+"\n"+css+"</style>")
      .replace("<!-- app -->",()=>"<!-- "+license.trim()+" -->\n<script>const orbitFiles="+
        JSON.stringify({media,version,shader,clear,regular})+";\n"+script.text+"</script>");
    assert.doesNotMatch(script.text,/<\/script/i);
    assert.doesNotMatch(html,/<(?:script|link)\b[^>]*(?:src|href)=/i);
    await writeFile(destination,html,{flag:"wx"});
    return version;
  } finally { await rm(work,{recursive:true,force:true}); }
}

if (import.meta.main) {
  if (process.argv.length !== 3) throw Error("Use node site/orbit/build.mjs <new HTML file>");
  console.log("Orbit",await buildOrbit(process.argv[2]),process.argv[2]);
}
