// Drive only the public CLI. Every assertion reads a fresh inspection result.
import assert from "node:assert/strict";
import {spawnSync} from "node:child_process";

const rows = [
  ["maya",75.5,["later"]],
  ["nico",111.75,["remind"]],
  ["iris",140.75,["later","flag"]],
];
const requests = [];
function send(op,options={}) {
  const id = requests.length+1;
  requests.push({id,op,...options});
  return id;
}
const initial = send("tree");
const cases = [];
for (const [id,width,names] of rows) for (const key of names) {
  send("focus",{target:id});
  const opened = send("key",{key:"ArrowRight"});
  const targets = names.map(name=>id+"."+name);
  send("verify",{targets});
  const acted = send("tap",{target:id+"."+key});
  cases.push({id,width,targets,opened,acted,key});
}
const reset = send("tap",{target:"inbox.reset"});
send("quit");

for (const options of [
  ["--renderer","webgl","--viewport","390x520"],
  ["--renderer","opaque","--viewport","820x1180","--appearance","dark","--reduced-motion"],
]) {
  const run = spawnSync(process.execPath,["site/scripts/inspect.mjs","drive","app/inbox","--capture","never",...options],
    {input:requests.map(r=>JSON.stringify(r)).join("\n")+"\n",encoding:"utf8",maxBuffer:8*1024*1024,timeout:90000});
  if (run.error) throw run.error;
  const replies = run.stdout.trim().split("\n").map(line=>JSON.parse(line));
  assert.equal(replies.length,requests.length+1,run.stderr);
  for (const reply of replies) assert.equal(reply.status,"passed",JSON.stringify([reply.id,reply.op,reply.reason]));
  assert.equal(run.status,0,run.stderr);
  const node = (step,id)=>{
    const item = replies[step].tree.nodes.find(n=>n.id===id);
    assert(item,id);
    return item;
  };
  for (const {id,width,targets,opened,acted,key} of cases) {
    assert.equal(node(initial,id).expanded,false);
    assert.equal(node(opened,id).expanded,true);
    assert.equal(node(opened,id+".tray").rect.width,width);
    assert.equal(node(initial,id).rect.x-node(opened,id).rect.x,width);
    for (const target of targets) {
      assert.equal(node(opened,target).rect.width,width/targets.length);
      assert.equal(node(acted,target+"-set").visible,target===id+"."+key);
      assert.equal(node(reset,target+"-set").visible,false);
    }
    assert.equal(node(acted,id).focused,true);
    assert.equal(node(acted,id).expanded,false);
    assert.equal(node(acted,id+".tray").hidden,true);
  }
  console.log(replies[0].backend,"Inbox passed all three tray widths, four actions and reset");
}
