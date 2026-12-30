// Run the embedded script with a tiny DOM test double, no browser or network.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const nodes = {};
function make() {
  return { children: [], replaceChildren(){this.children=[];},
           append(child){this.children.push(child);}, setAttribute(k,v){this[k]=v;} };
}
const document = {getElementById(id){return nodes[id]??=make();}, createElement: make};
const script = fs.readFileSync('HOLMES.html','utf8').split('<script>')[1].split('</script>')[0];
const ctx = vm.createContext({document,TextDecoder});
vm.runInContext(script,ctx);
function testPair(){
  assert.match(nodes.headline.textContent,/요약은/);
  assert.equal(nodes.checks.children.length,3);
  nodes.again.onclick();
  assert.match(nodes.headline.textContent,/모든 기록이 일치/);
  nodes.reset.onclick();
  assert.match(nodes.headline.textContent,/요약은/);
}
testPair();
nodes.events.onclick();
testPair();
async function upload(text){
  const file={name:'data.json',size:text.length,arrayBuffer:async()=>Buffer.from(text)};
  await nodes.file.onchange({target:{files:[file]}});
}
(async()=>{
  const data=fs.readFileSync('examples/rows.json','utf8');
  await upload(data);
  testPair();
  await upload(fs.readFileSync('examples/events.json','utf8'));
  assert.match(nodes.headline.textContent,/다른 기록/);
  nodes.again.onclick();
  assert.match(nodes.headline.textContent,/모든 기록이 일치/);
  const c=JSON.parse(data);
  c.sources.before='Ｆixture';
  await upload(JSON.stringify(c));
  assert.match(nodes.headline.textContent,/보류/);
  c.permission='execute';
  await upload(JSON.stringify(c));
  assert.equal(nodes.again.disabled,true);
  await upload('{');
  assert.equal(nodes.checks.children.length,0);
  assert.equal(nodes.data.textContent,'');
  console.log('PASS: two demos, two imports, shared source, scope, invalid input');
})();
