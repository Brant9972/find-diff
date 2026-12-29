/* Automated coverage for preference-based drawing without changing identity records. */
"use strict";
const assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path");
const mod=require("./regional-draw.js");
const root=__dirname,policy=JSON.parse(fs.readFileSync(path.join(root,"regional-draw-policy.json"),"utf8"));
assert.equal(policy.schemaVersion,1);
assert(policy.mainlandHongkongMaxShareForShortRounds>0&&policy.mainlandHongkongMaxShareForShortRounds<=.15);
assert(policy.weights.hongkong<policy.weights.default);
assert(policy.weights.mainland<policy.weights.default);
assert.equal(new Set(policy.lowFrequencyNames.mainland).size,policy.lowFrequencyNames.mainland.length);
assert.equal(new Set(policy.lowFrequencyNames.hongkong).size,policy.lowFrequencyNames.hongkong.length);
const overlap=policy.lowFrequencyNames.mainland.filter(name=>policy.lowFrequencyNames.hongkong.includes(name));
assert.deepEqual(overlap,[],"A person must not be in both low-frequency markets");
const allRoster=[
 ["roster.json","singers"],["actors-roster.json","actors"],["variety-roster.json","variety"]
].flatMap(([file,key])=>JSON.parse(fs.readFileSync(path.join(root,file),"utf8"))[key]);
const canonical=new Map(allRoster.map(q=>[q.name,q.id]));
for(const [kind,names] of Object.entries(policy.lowFrequencyNames)){
 for(const name of names)assert(canonical.has(name),"Unknown regional classification entry: "+kind+"/"+name);
}
assert.equal(mod.regionOf({id:"s197",name:"劉德華"},policy),"hongkong");
assert.equal(mod.regionOf({id:"s271",name:"那英"},policy),"mainland");
assert.equal(mod.regionOf({id:"s001",name:"周杰倫"},policy),"taiwan");
assert.equal(mod.regionOf({id:"unmapped-test-id",name:"未建檔測試人物"},policy),"default");
assert.equal(mod.regionOf({id:"kr3_20261108_08",name:"金世正"},policy),"korea");
// Weighted sampling is randomized but never permits a short-round surplus
// while enough unseen people from other regions exist.
const HK=policy.lowFrequencyNames.hongkong.slice(0,45).map((name,i)=>({id:"hk"+i,name}));
const CN=policy.lowFrequencyNames.mainland.slice(0,25).map((name,i)=>({id:"cn"+i,name}));
const TW=Array.from({length:70},(_,i)=>({id:"tw"+i,name:"臺灣測試藝人"+i}));
const KR=Array.from({length:15},(_,i)=>({id:"kr3_20261108_"+String(i+40).padStart(2,"0"),name:"韓國測試藝人"+i}));
const universe=[...HK,...CN,...TW,...KR];
const regionById=new Map(universe.map(q=>[q.id,mod.regionOf(q,policy)]));
const lowCount=deck=>deck.filter(id=>["hongkong","mainland"].includes(regionById.get(id))).length;
function rng(seed){return ()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296;};}
for(let i=1;i<=300;i++){
 const deck10=mod.makeDeck(universe,[],10,policy,rng(i));
 const deck20=mod.makeDeck(universe,[],20,policy,rng(i+5000));
 assert.equal(deck10.length,10);assert.equal(new Set(deck10).size,10);
 assert.equal(deck20.length,20);assert.equal(new Set(deck20).size,20);
 assert(lowCount(deck10)<=1,"Too many mainland/HK faces in 10-question round");
 assert(lowCount(deck20)<=2,"Too many mainland/HK faces in 20-question round");
}
const full=mod.makeDeck(universe,[],universe.length,policy,rng(200));
assert.equal(full.length,universe.length);
assert.equal(new Set(full).size,universe.length);
assert(lowCount(full)===HK.length+CN.length,"All pool must include Hong Kong and mainland celebrities");
// The cap is hard, even when only low-frequency IDs remain unseen.
const small=[...HK.slice(0,4),...TW.slice(0,30)];
const chosen=mod.makeDeck(small,TW.slice(1,30).map(q=>q.id),10,policy,rng(42));
assert.equal(lowCount(chosen),1);
assert(chosen.includes(TW[0].id));
const tired=TW.slice(0,30);
const repeated=mod.makeDeck(tired,tired.map(q=>q.id),10,policy,rng(42));
assert.deepEqual(new Set(repeated),new Set(tired.slice(0,10).map(q=>q.id)));
assert.equal(new Set(mod.makeDeck(universe,[],10,policy,()=>.5)).size,10);
const people=new Map(["questions","actors","variety"].flatMap(n=>require("./"+n+".json").questions.map(q=>[q.id,q])));
const catalog=require("./quiz-catalog.js");
const isLow=id=>mod.low(mod.regionOf(people.get(id),policy));
assert.deepEqual(new Set(Object.keys(catalog.tierById)),new Set(people.keys()));
assert.deepEqual(new Set(catalog.limitedIds),new Set([...people.keys()].filter(isLow)));
assert(Object.values(catalog.tierById).every(t=>[0,1,2].includes(t)));
assert.equal(catalog.topics.length,6);
assert.equal(new Set(catalog.topics.map(t=>t.mode)).size,6);
const tiers={easy:[9,1,0],normal:[6,3,1],hard:[3,4,3]};
for(const [difficulty,expected] of Object.entries(tiers)){
 const big=[...people.values()];
 let recent=[];
 for(let i=1;i<=160;i++){
  const count=i%2?10:20;
  const options={catalog,difficulty,excludeLow:i%3===0};
  const deck=mod.makeDeck(big,recent,count,policy,rng(180+i),options);
  assert.equal(new Set(deck).size,count);
  assert(deck.every(id=>!recent.slice(-150).includes(id)),"Repeated a recent person in a large pool");
  assert(deck.filter(isLow).length<=(options.excludeLow?0:count/10));
  if(i<=4)assert.deepEqual(expected.map((_,tier)=>deck.filter(id=>catalog.tierById[id]===tier).length),expected.map(n=>n*count/10));
  recent.push(...deck);
 }
 for(const t of catalog.topics){
  assert.equal(t.ids.length,new Set(t.ids).size);
  assert(t.ids.every(id=>people.has(id)));
  if(t.mode==="korea")assert(t.ids.every(id=>policy.primaryMarketsById[id]==="korea"));
  const group=t.ids.map(id=>people.get(id));
  let history=[];
  for(let i=1;i<=30;i++){
   const excludeLow=i%2===0;
   const deck=mod.makeDeck(group,history,20,policy,rng(200+i),{catalog,difficulty,excludeLow});
   assert.equal(new Set(deck).size,20);
   assert(deck.every(id=>t.ids.includes(id)));
   assert(deck.filter(isLow).length<=(excludeLow?0:2));
   history.push(...deck);history=history.slice(-150).filter((id,i,a)=>a.lastIndexOf(id)===i);
  }
  const all=mod.makeDeck(group,history,group.length,policy,rng(123),{catalog,difficulty,all:true,excludeLow:true});
  assert.deepEqual(new Set(all),new Set(t.ids.filter(id=>!isLow(id))));
 }
}
const mid=Object.keys(catalog.tierById).find(id=>catalog.tierById[id]===1);
assert.equal(mod.tierOf(mid,catalog,{[mid]:2}),0);
assert.equal(mod.tierOf(mid,catalog,{[mid]:-2}),2);
console.log("PASS: 6 themes, all three difficulty mixes, hard caps, opt-out, recent history and local familiarity");
