/* Run from project root with a local server on :8107 or pass --live after deployment. */
"use strict";
const fs=require("node:fs"),path=require("node:path"),assert=require("node:assert/strict");
const crypto=require("node:crypto"),puppeteer=require("puppeteer-core");
const {setTimeout:pause}=require("node:timers/promises");
const live=process.argv.includes("--live");
const base=live?"https://brant9972.github.io/find-diff/singer/":"http://127.0.0.1:8107/singer/";
const original=require("./batches/tw-kr-20261229-review.json");
const latest=require("./intake/latest.json");
assert(/^[a-z0-9-]+$/.test(latest.batch));
const evidenceFile="batches/"+latest.batch+"-review.json";
const current=require("./"+evidenceFile);
assert.equal(latest.batch,current.batch);
assert(current.entries.length>0,"Release needs actual approved photos");
const now=new Set(current.entries.map(e=>e.id));
assert.equal(now.size,current.entries.length);
// Play the newest batch first. Continue testing the original mobile regression set.
const batch={entries:[...current.entries,...original.entries.filter(e=>!now.has(e.id))]};
const variants=require("./photo-variants.json"), hints=require("./hints.json").entries;
const catalog=require("./quiz-catalog.js"), markets=require("./regional-draw-policy.json").primaryMarketsById;
const people=new Map(["questions","actors","variety"].flatMap(n=>require("./"+n+".json").questions.map(q=>[q.id,q])));
const digest=bytes=>crypto.createHash("sha256").update(bytes).digest("hex");
const KEY="singer-face-quiz-v1",PROFILE="singer-face-quiz-profile-v1";
const read=f=>fs.readFileSync(path.join(__dirname,f));
const expected=["intake/latest.json",evidenceFile,"index.html","style.css","regional-draw.js","game.js","quiz-catalog.js","questions.json","actors.json","variety.json","hints.json","photo-variants.json","regional-draw-policy.json"];
async function checkFile(file,hash,attempt){
 const r=await fetch(base+file+"?qa="+process.env.GITHUB_SHA+"-"+attempt,{cache:"no-store",signal:AbortSignal.timeout(20000)});
 assert.equal(r.status,200,file+" HTTP "+r.status);
 assert.equal(digest(Buffer.from(await r.arrayBuffer())),hash,file+" differs from checkout");
}
async function checkServer(){
 for(let i=0;;i++){
  try{
   await checkFile("index.html",digest(read("index.html")),i);
   await Promise.all(expected.filter(f=>f!=="index.html").map(f=>checkFile(f,digest(read(f)),i)));
   break;
  }catch(e){
   if(i>=(live?30:1))throw e;
   console.log("Waiting for current page",e.message.slice(0,90));await pause(live?10000:500);
  }
 }
 for(let i=0;i<batch.entries.length;i+=4){
  await Promise.all(batch.entries.slice(i,i+4).map(async e=>{
   assert.equal(digest(read(e.photo)),e.gameSha256);
   await checkFile(e.photo,e.gameSha256,0);
  }));
 }
 console.log("HTTP 200 and byte match:",expected.length,"game files,",batch.entries.length,"portraits");
}
async function run(){
 await checkServer();
 const chrome=["/usr/bin/google-chrome","/usr/bin/chromium","/usr/bin/chromium-browser"].find(fs.existsSync);
 const browser=await puppeteer.launch({executablePath:chrome,args:["--no-sandbox","--disable-dev-shm-usage"]});
 try{
  const dir="qa-output/"+(live?"published":"preview");fs.mkdirSync(dir,{recursive:true});
  const page=await browser.newPage(),errors=[];
  page.on("pageerror",e=>errors.push(String(e)));
  page.on("dialog",d=>d.accept());
  page.setDefaultTimeout(15000);
  const viewport=(width,height)=>page.setViewport({width,height,deviceScaleFactor:1,isMobile:true,hasTouch:true});
  const fit=async()=>assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),"Horizontal overflow");
  const snap=name=>page.screenshot({path:dir+"/"+name+".png",fullPage:true});
  const state=()=>page.evaluate(k=>JSON.parse(localStorage.getItem(k)),KEY);
  const ready=()=>page.waitForFunction(()=>!document.getElementById("portrait").hidden);
  const text=id=>page.$eval("#"+id,e=>e.textContent);
  const click=id=>page.$eval("#"+id,b=>b.click());
  const reload=async()=>{await page.reload({waitUntil:"domcontentloaded"});await ready();};
  const seed=async data=>{await page.evaluate((k,v)=>localStorage.setItem(k,JSON.stringify(v)),KEY,data);await reload();};
  await viewport(390,844);
  await page.goto(base+"?qa="+Date.now(),{waitUntil:"domcontentloaded"});await ready();await fit();
  assert.equal((await state()).difficulty,"normal");
  await page.click('[data-level="easy"]');
  assert.equal((await state()).difficulty,"normal","Draft should preserve active round");
  await page.click("#browseTopics");await fit();await snap("themes");
  assert.equal(await page.$$eval("#topicTray button",b=>b.length),6);
  await page.click('#topicTray [value="drama"]');await page.click("#excludeLow");await page.click("#startRound");await ready();
  const started=await state();assert(started.excludeLow&&started.difficulty==="easy");
  await snap("start");await page.click("#hintButton");await page.click("#initialButton");
  assert.match(await text("potential"),/60 分/);await page.click("#choiceButton");await fit();
  const before=await state();assert.equal(new Set(before.choices).size,4);
  assert(before.choices.includes(before.deck[0]));
  assert(!before.choices.some(id=>["mainland","hongkong"].includes(markets[id])));
  await reload();assert.deepEqual((await state()).choices,before.choices);
  assert.equal((await state()).initialUsed,true);
  assert.match(await text("potential"),/20 分/);await snap("choices");
  await page.$$eval("#choices button",(buttons,i)=>buttons[i].click(),before.choices.indexOf(before.deck[0]));
  assert.equal((await state()).score,20);
  await reload();assert.equal((await state()).score,20);
  await page.click("#report summary");await page.select("#reason","別名沒有判對");
  assert((await text("reportText")).includes(before.variant));
  const body=await page.$eval("#reportLink",a=>new URL(a.href).searchParams.get("body"));
  assert.equal(body,await text("reportText"));await fit();await snap("report");
  await click("next");await ready();await click("choiceButton");
  const second=await state();
  await page.$$eval("#choices button",(buttons,i)=>buttons[i].click(),second.choices.findIndex(id=>id!==second.deck[1]));
  assert((await state()).finished&&!(await state()).won);assert.equal((await state()).score,20);
  await page.select("#roundSize","20");
  for(const [i,t] of catalog.topics.entries()){
   await viewport(...[[320,700],[390,844],[440,956]][i%3]);
   await page.select("#quizMode",t.mode);await page.click('[data-level="hard"]');
   await click("startRound");await ready();
   const s=await state();assert.equal(s.mode,t.mode);assert.equal(s.difficulty,"hard");
   assert.equal(s.deck.length,20);assert(s.deck.every(id=>t.ids.includes(id)&&!["hongkong","mainland"].includes(markets[id])));
   await fit();if(i===0)await snap("compact");if(i===5)await snap("wide");
  }
  await page.select("#quizMode","mixed");await page.select("#roundSize","all");await click("startRound");await ready();
  assert.equal((await state()).deck.length,[...people.keys()].filter(id=>!["hongkong","mainland"].includes(markets[id])).length);
  const lastPhoto={},afterPhoto={},deck=batch.entries.map(e=>e.id);
  assert.equal(people.size,latest.after,"Wrong live roster size");
  const newPeople=current.entries.filter(e=>people.get(e.id)?.photo===e.photo);
  assert.equal(newPeople.length,latest.after-latest.before,"Roster delta differs from approved people");
  assert.equal(new Set(deck).size,deck.length);
  for(const e of batch.entries){
   const q=people.get(e.id);assert.equal(q.name,e.name);assert(hints[e.id]);
   assert.notEqual(markets[e.id],"japan");
   if(q.photo===e.photo)assert(["taiwan","korea"].includes(markets[e.id]),e.name);
   if(q.photo!==e.photo){
    const photos=[q,...variants[e.id]],i=photos.findIndex(v=>v.photo===e.photo);
    assert(i>0,e.photo);lastPhoto[e.id]=photos[i-1].photo;
    afterPhoto[e.id]=photos[(i+1)%photos.length].photo;
   }
  }
  await viewport(390,844);
  await page.evaluate((k,v)=>localStorage.setItem(k,JSON.stringify({lastPhoto:v})),PROFILE,lastPhoto);
  const round={version:1,mode:"mixed",roundSize:0,pos:0,deck,stage:0,variant:null};
  await seed(round);
  for(const [i,e] of batch.entries.entries()){
   await ready();const q=people.get(e.id);
   const card=await page.$eval("#portrait",p=>[p.getAttribute("src"),p.naturalWidth,p.naturalHeight]);
   assert.deepEqual(card,[e.photo,600,720],e.name);
   if(q.photo!==e.photo){await reload();assert.equal((await state()).variant,e.photo);}
   await click("hintButton");
   const hint=await text("hintText");
   assert(Object.values(hints[e.id]).some(x=>hint.includes(x.title)),e.name+" work");
   for(const [j,key] of ["eyes","nose","mouth","chin","full"].entries()){
    if(j)await click("revealMore");
    const ok=await page.$eval("#portrait",(img,r)=>{
     const test=document.createElement("div");
     test.style.clipPath="inset("+(r[1]*100)+"% "+((1-r[2])*100)+"% "+((1-r[3])*100)+"% "+(r[0]*100)+"%)";
     return test.style.clipPath&&img.style.clipPath===test.style.clipPath;
    },e.reveal[key]);
    assert(ok,e.name+" "+key);
   }
   await page.evaluate(name=>{
    document.getElementById("answer").value=name;document.getElementById("guessForm").requestSubmit();
   },q.aliases.at(-1)||q.name);
   assert((await state()).won,e.name+" alias");
   assert.equal((await state()).score,(i+1)*10);
   assert.equal(await page.$eval("#creditLink",a=>a.getAttribute("href")),e.source);
   assert((await text("creditText")).includes(e.artist));
   assert((await text("reportText")).includes(e.photo));
   console.log("PLAYED",e.id,e.name,e.photo,hint);
   await click("next");
  }
  assert.equal(await text("summaryRate"),"100%");
  const alt=batch.entries.find(e=>Object.hasOwn(lastPhoto,e.id));
  await seed({...round,deck:[alt.id]});
  assert.equal((await state()).variant,afterPhoto[alt.id]);
  await page.evaluate(()=>localStorage.setItem("singer-face-quiz-seen-v1",JSON.stringify(Object.keys(window.FaceStarCatalog.tierById).slice(0,200))));
  await reload();
  assert.equal(await page.evaluate(()=>JSON.parse(localStorage.getItem("singer-face-quiz-seen-v1")).length),150);
  assert.deepEqual(errors,[]);
  const summary=(live?"LIVE VERIFIED ":"PREVIEW ONLY ")+latest.batch+" | "+latest.before+" -> "+people.size+
   " | new people "+newPeople.length+" | alternate portraits "+(now.size-newPeople.length)+" | images played "+now.size;
  console.log(summary);
  if(process.env.GITHUB_STEP_SUMMARY)fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY,summary+"\n");
  console.log("PASS",live?"LIVE":"LOCAL",people.size,"people",batch.entries.length,"five-stage plays,",Object.keys(lastPhoto).length,"alternates");
 }finally{await browser.close();}
}
run().catch(e=>{console.error(e);process.exitCode=1;});
