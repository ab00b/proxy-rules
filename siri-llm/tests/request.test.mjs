import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import vm from "node:vm";
import { send } from "../patches/astra.mjs";

const script = readFileSync("dist/siri-astra.js", "utf8");
const key = "mock-credential-never-persist";
const url = "https://prod-yabuli.qianwen.com/v1/sessions/responses";
async function run({ agent = "Siri", search = false, argument = key, body, store = new Map(), target = url } = {}) {
  const calls = [], logs = [];
  const output = [{type:"message",content:[{type:"output_text",text:"银杏九号",annotations:search ?
    [{type:"url_citation",url:"https://example.org/news",end_index:4}] : []}]}];
  if (search) output.unshift({type:"web_search_call",action:{type:"search",query:"private-query"},status:"completed"});
  const result = await new Promise(resolve => vm.runInNewContext(script, {
    $script:{startTime:Date.now()/1000}, $environment: {"surge-version":"6.9"}, $argument:argument, $done:resolve,
    $request:{url:target, method:"POST",headers:{"User-Agent":agent},body:JSON.stringify(body ??
      {input:[{type:"message",message:{role:"user",content:"问千问，请回答"}}]})},
    $persistentStore:{read:k=>store.get(k),write:(v,k)=>{store.set(k,v);return true;}},
    $httpClient:{post(req,cb){
      calls.push(req);
      cb(null,{status:200,headers:{"content-type":"application/json"}},JSON.stringify({
        status:"completed", model:"gpt-6.3-astra", reasoning:{effort:"medium"}, output,
      }));
    }},
    console:{log:(...args)=>logs.push(args.join(" "))}, setTimeout, clearTimeout,
  }));
  assert.ok(!JSON.stringify([result,logs,[...store]]).includes(key));
  return {result,calls,store};
}
for (const search of [false,true]) test(search ? "search and clickable citation" : "ordinary chat", async () => {
  const {result,calls,store} = await run({search});
  assert.equal(calls.length,1);
  const [req] = calls;
  assert.equal(req.url,"https://api.openai.com/v1/responses");
  assert.equal(req.headers.Authorization,"Bearer "+key);
  assert.equal(req["auto-redirect"],false);
  const b = JSON.parse(req.body);
  assert.equal(b.model,"gpt-6.3-astra");
  assert.equal(b.service_tier,"default");
  assert.equal(b.reasoning.effort,"medium");
  assert.equal(b.store,false);
  assert.equal(b.tool_choice,"auto");
  assert.deepEqual(b.tools,[{type:"web_search",external_web_access:true}]);
  assert.equal(result.response.status,200);
  assert.match(result.response.body,/银杏九号/);
  const diagnostic = JSON.parse(store.get("SiriAstra.Last"));
  assert.equal(diagnostic.citations,Number(search));
  assert.equal(diagnostic.web.length,Number(search));
  if (search) {
    assert.match(result.response.body,/https:\/\/example.org\/news/);
    assert.equal(diagnostic.web[0].status,"completed");
    assert.ok(!JSON.stringify(diagnostic).includes("private-query"));
  }
});
test("follow-up keeps context", async () => {
  const {store,result} = await run();
  const session = result.response.body.match(/sess_[\w-]+/)[0];
  const {calls} = await run({store,target:url.replace("responses",session+"/responses")});
  assert.match(calls[0].body,/银杏九号/);
});
test("non-chat features pass through", async () => {
  for(const agent of ["WritingTools","VisualIntelligence"]) {
    const {result,calls}=await run({agent});
    assert.equal(calls.length,0);
    assert.equal(result.response,undefined);
  }
});
test("no key or wrong destination never sends",async()=>{
  assert.equal((await run({argument:""})).calls.length,0);
  await assert.rejects(send(()=>assert.fail(),{url:"https://example.org",method:"POST"}),/Unexpected destination/);
});
