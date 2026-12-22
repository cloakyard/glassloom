// Building this target uses only Node, FFmpeg and files already in the repo.
import {copyFile,mkdir,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {soundtrack} from "./media.mjs";

const target = process.argv[2];
if (!target || process.argv.length!==3) throw Error("Use node site/orbit/native.mjs <new directory>");
const media = soundtrack();
await mkdir(target);
await mkdir(join(target,"Orbit"));
await mkdir(join(target,"Orbit.xcodeproj"));
for (const file of ["Orbit.xcconfig","Orbit.xcodeproj/project.pbxproj","Orbit/Orbit.swift"]) {
  await copyFile(new URL("../../reference/Orbit/"+file,import.meta.url),join(target,file));
}
await copyFile(new URL("../../LICENSE",import.meta.url),join(target,"LICENSE"));
for (const [name,source] of Object.entries(media)) {
  const ext = source.startsWith("data:image") ? "webp" : "mp3";
  await writeFile(join(target,"Orbit",name+"."+ext),Buffer.from(source.split(",")[1],"base64"));
}
