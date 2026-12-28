// Build both copies of Orbit from the same frame and audio sources.
import {execFileSync} from "node:child_process";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {arrangement} from "./music.mjs";

const root = fileURLToPath(new URL("../../",import.meta.url));
const film = join(root,"artwork/film");
const encode = (args,input) => execFileSync("ffmpeg",["-nostdin","-v","error",...args,"pipe:1"],
  {input,maxBuffer:16*1024*1024});
const data = (type,bytes) => "data:"+type+";base64,"+bytes.toString("base64");

export function soundtrack() {
  const media = {};
  // Some macOS FFmpeg packages omit libwebp. Use the standalone encoder
  // only for that configuration so decoding errors still fail the build.
  const encoders = execFileSync("ffmpeg",["-hide_banner","-encoders"],{encoding:"utf8"});
  const webp = /\blibwebp\b/.test(encoders);
  for (const name of ["camp","woodland"]) {
    // Send the encoder's complete still image to stdout. The WebP muxer
    // in FFmpeg 6 tries to seek back to the RIFF size on a pipe, leaving
    // zero in the header and appending the four size bytes to the end.
    const input = join(film,name+".png");
    const image = webp
      ? encode(["-i",input,"-frames:v","1","-c:v","libwebp","-quality","92","-f","image2pipe"])
      : execFileSync("cwebp",["-quiet","-q","92",input,"-o","-"],{maxBuffer:16*1024*1024});
    if (image.toString("ascii",0,4)!=="RIFF" || image.toString("ascii",8,12)!=="WEBP" ||
        image.readUInt32LE(4)!==image.length-8) throw Error("Incomplete WebP for "+name);
    media[name] = data("image/webp",image);
  }
  const mp3 = ["-vn","-ac","2","-ar","44100","-c:a","libmp3lame","-b:a","112k","-f","mp3"];
  media.light = data("audio/mpeg",encode(["-i",join(root,"site/public/media/glassloom-0.2-preview.mp4"),...mp3]));
  const samples = {};
  for (const name of ["piano-f4","marimba-c4","bass-d1"]) {
    const raw = encode(["-i",join(film,"samples",name+".flac"),"-ac","1","-ar","32000","-f","f32le"]);
    samples[name] = new Float32Array(raw.buffer,raw.byteOffset,raw.length/4);
  }
  for (const name of ["hour","canopy"]) {
    media[name] = data("audio/mpeg",encode(["-f","f32le","-ar","32000","-ac","2","-i","pipe:0",...mp3],
      arrangement(name,samples)));
  }
  return media;
}
