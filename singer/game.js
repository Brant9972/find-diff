(() => {
"use strict";
const KEY="singer-face-quiz-v1", HISTORY="singer-face-quiz-seen-v1", PROFILE="singer-face-quiz-profile-v1";
const el=Object.fromEntries(Array.from(document.querySelectorAll("[id]"),n=>[n.id,n]));
const levels={easy:"簡單",normal:"普通",hard:"困難"};
const levelButtons=document.querySelectorAll("[data-level]");
const roles=["singer","actor","variety"];
const catalog=window.FaceStarCatalog||{topics:[],limitedIds:[]}, draw=window.FaceStarRegionDraw;
const topics=new Map(catalog.topics.map(t=>[t.mode,t]));
const modeLabels={singer:"歌手",actor:"演員",variety:"綜藝",mixed:"全部混合",...Object.fromEntries(catalog.topics.map(t=>[t.mode,t.label]))};
const labels=["眼睛","鼻子","嘴巴","下巴","全臉"],revealKeys=["eyes","nose","mouth","chin","full"];
const banks={},everyone=new Map();
let bank=[],byId=new Map(),state,seen=[],profile,hints={},policy,variants={},photo;
let loading=true,photoToken=0,empty=false,draftLevel="normal";
function normalize(text){return String(text).normalize("NFKC").toLocaleLowerCase().replace(/[^\p{L}\p{N}]/gu,"");}
function shuffle(items){
 const out=[...items];
 for(let i=out.length-1;i>0;i--){const j=Math.floor(Math.random()*(i+1));[out[i],out[j]]=[out[j],out[i]];}
 return out;
}
function pool(mode,exclude=false){
 const t=topics.get(mode);
 const items=t?t.ids.map(id=>everyone.get(id)).filter(Boolean):banks[mode]||Array.from(everyone.values());
 return exclude?items.filter(q=>!draw.low(draw.regionOf(q,policy))):items;
}
function setPool(mode,exclude){
 bank=pool(mode,exclude);
 byId=new Map(bank.map(q=>[q.id,q]));
}
function read(key){
 try{return JSON.parse(localStorage.getItem(key)||"null");}
 catch{el.saveWarning.hidden=false;return null;}
}
function write(key,value){
 try{localStorage.setItem(key,JSON.stringify(value));}catch{el.saveWarning.hidden=false;}
}
function save(){write(KEY,state);}
function readHistory(old){
 const stored=read(HISTORY);
 const prior=Array.isArray(stored)?stored:Array.isArray(old?.deck)?old.deck.slice(0,old.pos+1):[];
 seen=[...new Set(prior.filter(id=>everyone.has(id)).reverse())].slice(0,150).reverse();
 const saved=read(PROFILE);
 profile={familiarity:{},lastPhoto:{}};
 for(const id of everyone.keys()){
  const score=saved?.familiarity?.[id],last=saved?.lastPhoto?.[id];
  if(Number.isInteger(score)&&Math.abs(score)<=2)profile.familiarity[id]=score;
  if(variants[id]&&typeof last==="string")profile.lastPhoto[id]=last;
 }
}
function remember(id){
 seen=[...seen.filter(x=>x!==id),id].slice(-150);write(HISTORY,seen);
}
function fresh(roundSize=10,mode="singer",difficulty="normal",excludeLow=false){
 setPool(mode,excludeLow);
 const deck=draw.makeDeck(bank,seen,roundSize||bank.length,policy,Math.random,
  {all:!roundSize,difficulty,catalog,excludeLow,familiarity:profile.familiarity});
 return {version:1,mode,roundSize,difficulty,excludeLow,deck,pos:0,stage:0,hintUsed:false,initialUsed:false,
  choices:null,variant:null,tried:[],finished:false,won:false,score:0,correct:0,completed:0};
}
function restore(old){
 if(!old||old.version!==1||!Array.isArray(old.deck)||!Number.isInteger(old.pos)||old.pos<0||old.pos>old.deck.length)return fresh();
 if(old.mode==="creator")return fresh([10,20].includes(old.roundSize)?old.roundSize:10);
 const mode=Object.hasOwn(modeLabels,old.mode)?old.mode:"singer";
 const roundSize=[10,20].includes(old.roundSize)?old.roundSize:0;
 const difficulty=Object.hasOwn(levels,old.difficulty)?old.difficulty:"normal";
 const excludeLow=old.excludeLow===true;
 setPool(mode,excludeLow);
 if(!bank.length)return fresh();
 const valid=[...new Set(old.deck.filter(id=>byId.has(id)))];
 const prior=new Set(old.deck.slice(0,old.pos)),done=valid.filter(id=>prior.has(id));
 const current=old.deck[old.pos],same=byId.has(current)&&valid[done.length]===current;
 // Keep a saved deck fixed while the roster grows. Replace only retired IDs.
 const deck=valid.slice(0,roundSize||valid.length);
 if(old.pos<old.deck.length&&deck.length<old.deck.length){
  const low=id=>draw.low(draw.regionOf(byId.get(id),policy));
  let allowance=roundSize?roundSize/10-deck.filter(low).length:Infinity;
  const candidates=draw.makeDeck(bank,seen,bank.length,policy,Math.random,{all:true});
  for(const id of candidates){
   if(deck.length>=Math.min(old.deck.length,roundSize||bank.length))break;
   if(deck.includes(id)||low(id)&&allowance<=0)continue;
   deck.push(id);if(low(id))allowance--;
  }
 }
 if(!deck.length)return fresh(roundSize,mode,difficulty,excludeLow);
 const choices=same&&Array.isArray(old.choices)&&old.choices.length===4&&new Set(old.choices).size===4
  &&old.choices.includes(current)&&old.choices.every(id=>byId.has(id))?old.choices:null;
 return {version:1,mode,roundSize,difficulty,excludeLow,deck,pos:Math.min(done.length,deck.length),
  stage:same&&Number.isInteger(old.stage)?Math.max(0,Math.min(4,old.stage)):0,
  hintUsed:same&&old.hintUsed===true,initialUsed:same&&old.initialUsed===true,
  variant:same?old.variant:null,choices,
  tried:same&&Array.isArray(old.tried)?old.tried.filter(x=>typeof x==="string").slice(0,8):[],
  finished:same&&old.finished===true,won:same&&old.won===true,
  score:Number.isFinite(old.score)?Math.max(0,Math.min(1e7,old.score)):0,
  correct:Number.isInteger(old.correct)?Math.max(0,old.correct):0,
  completed:Number.isInteger(old.completed)?Math.max(0,old.completed):done.length};
}
function question(){return state&&byId.get(state.deck[state.pos]);}
function message(text,kind=""){el.message.textContent=text;el.message.className="message "+kind;}
function updateRoundOption(){
 const mode=el.quizMode.value,count=pool(mode,el.excludeLow.checked).length;
 const all=el.roundSize.value==="all",cap=Number(el.roundSize.value)/10;
 el.roundSize.querySelector('option[value="all"]').textContent=window.innerWidth<=380?"全部":"全部（"+count+"）";
 for(const b of levelButtons){
  b.disabled=all;b.setAttribute("aria-pressed",String(!all&&draftLevel===b.dataset.level));
 }
 const info=all?"全題庫不限難度":el.excludeLow.checked?"不含港陸":mode==="korea"?"只出韓流題":"港陸最多 "+cap+" 題";
 const intro=topics.get(mode)?.description||({easy:"先從熟面孔開始",normal:"熟面孔搭配少量挑戰",hard:"考考你的追星記憶"})[draftLevel];
 el.setupInfo.textContent=(all?"":intro+" · ")+count+" 位 · "+info;
 for(const b of el.topicTray.children){
  b.setAttribute("aria-pressed",String(b.value===mode));
  b.firstElementChild.textContent=pool(b.value,el.excludeLow.checked).length+" 位";
 }
 el.startRound.disabled=!count;
}
function showMode(){
 const {mode,roundSize,difficulty,excludeLow}=state;
 const who=roles.includes(mode)?modeLabels[mode]:"明星";
 document.querySelector(".edition").textContent="五官挑戰";
 el.roundLabel.textContent=modeLabels[mode]+" · "+(roundSize?levels[difficulty]:"全部題目")+(excludeLow?" · 排除港陸":"");
 el.portrait.alt="本題"+who+"的五官線索";
 el.poolInfo.textContent=bank.length+" 位 · 優先避開最近 150 位 · 進度只存這台裝置";
 document.title="猜"+who+"・五官挑戰";
}
function reveal(){
 const rect=photo.reveal?.[revealKeys[state.stage]]||[[.08,.275,.92,.425],[.08,.275,.92,.59],[.08,.275,.92,.74],[.08,.275,.92,.92],[0,0,1,1]][state.stage];
 const r=state.finished?[0,0,1,1]:rect;
 el.portrait.style.clipPath="inset("+(r[1]*100)+"% "+((1-r[2])*100)+"% "+((1-r[3])*100)+"% "+(r[0]*100)+"%)";
 el.photoTag.textContent=state.finished?"答案揭曉":"線索 "+(state.stage+1)+"／5 · "+labels[state.stage];
 document.querySelectorAll("[data-stage]").forEach(node=>{
  const n=Number(node.dataset.stage);node.classList.toggle("active",n===state.stage&&!state.finished);
  node.classList.toggle("past",n<state.stage||state.finished);
  if(n===state.stage&&!state.finished)node.setAttribute("aria-current","step");else node.removeAttribute("aria-current");
 });
}
function points(extra=0){
 const deductions=state.stage+Number(state.hintUsed)+Number(state.initialUsed)+extra;
 return Math.min(state.choices?20:100,Math.max(10,100-20*deductions));
}
function workHint(){
 const entry=hints[question()?.id];
 const order=roles.includes(state.mode)?[state.mode]:state.mode==="mp3"?["singer","actor","variety"]:
  state.mode==="tv"?["variety","actor","singer"]:["actor","singer","variety"];
 return order.map(role=>entry?.[role]).find(h=>typeof h?.title==="string"&&h.title.trim()&&typeof h.kind==="string");
}
function initial(q){
 const name=q.name.trim();
 return name.match(/^(歐陽|上官|司馬|諸葛|夏侯|慕容)/u)?.[0]||Array.from(name)[0];
}
function renderHint(){
 const q=question(),hint=workHint(),ended=state.finished;
 el.hintPanel.hidden=ended&&!state.hintUsed&&!state.initialUsed;
 el.hintButton.hidden=el.initialButton.hidden=el.choiceButton.hidden=ended;
 el.hintButton.disabled=loading||ended||state.hintUsed||!hint;
 el.initialButton.disabled=loading||ended||state.initialUsed||Array.from(q.name).length<2;
 el.choiceButton.disabled=loading||ended||!!state.choices||bank.length<4;
 el.hintButton.textContent=state.hintUsed?"已看作品":hint?"看作品":"暫無作品";
 el.initialButton.textContent=state.initialUsed?"已看首字":"看姓氏／首字";
 el.choiceButton.textContent=state.choices?"已開四選一":"四選一";
 el.hintText.hidden=!state.hintUsed;
 el.hintText.textContent=state.hintUsed?(hint?hint.kind+"《"+hint.title+"》":"作品暫時無法載入，已保留使用紀錄。"):"";
 el.initialText.hidden=!state.initialUsed;
 el.initialText.textContent=state.initialUsed?"名字開頭是「"+initial(q)+"」":"";
 el.hintNote.textContent=ended?"":state.choices?"只能選一次，目前答對可得 "+points()+" 分。":"看作品或首字各扣 20 分，最低 10 分。四選一最多 20 分。";
}
el.hintButton.addEventListener("click",()=>{
 if(loading||!question()||state.finished||state.hintUsed||!workHint())return;
 state.hintUsed=true;save();render();
});
el.initialButton.addEventListener("click",()=>{
 if(loading||!question()||state.finished||state.initialUsed)return;
 state.initialUsed=true;save();render();
});
el.choiceButton.addEventListener("click",()=>{
 const q=question();if(loading||!q||state.choices||state.finished)return;
 const names=new Set([q.name,...q.aliases].map(normalize));
 const choices=[q.id];
 for(const other of shuffle(bank)){
  const aliases=[other.name,...other.aliases].map(normalize).filter(Boolean);
  if(aliases.some(name=>names.has(name)))continue;
  aliases.forEach(name=>names.add(name));choices.push(other.id);
  if(choices.length===4)break;
 }
 if(choices.length!==4){message("這一題暫無四選一，分數不變。");return;}
 state.choices=shuffle(choices);save();render();message("選一次就揭曉答案。");
 el.choices.scrollIntoView({block:"nearest"});
});
function renderChoices(){
 el.choices.hidden=!state.choices||state.finished;
 el.choices.replaceChildren();
 if(el.choices.hidden)return;
 for(const id of state.choices){
  const b=document.createElement("button");
  b.type="button";b.textContent=byId.get(id).name;b.disabled=loading;
  b.addEventListener("click",()=>finish(id===question().id));
  el.choices.append(b);
 }
}
const reportNotice="可以複製傳給出題者。送出 GitHub 問題會公開，請勿填寫個資。";
function updateReport(){
 const q=question();if(!q)return;
 const reason=el.reason.value, title="五官挑戰｜"+q.name+"｜"+reason;
 const body=[title,"人物 ID "+q.id,photo.photo,modeLabels[state.mode]+" · "+labels[state.stage],
   "作品提示 "+(workHint()?.title||"未載入")].join("\n");
 el.reportText.textContent=body;el.reportNote.textContent=reportNotice;
 el.reportLink.href="https://github.com/Brant9972/find-diff/issues/new?"+new URLSearchParams({title,body});
}
el.reason.addEventListener("change",updateReport);
el.copyReport.addEventListener("click",async()=>{
 try{
  await navigator.clipboard.writeText(el.reportText.textContent);
  el.reportNote.textContent="已複製，可以傳給出題者了。";
 }catch{
  const range=document.createRange();range.selectNodeContents(el.reportText);
  const selection=getSelection();selection.removeAllRanges();selection.addRange(range);
  el.reportNote.textContent="請長按上方文字複製。";
 }
});
function showResult(){
 const q=question();
 el.result.replaceChildren();
 const name=document.createElement("strong");name.textContent=q.name;
 const note=document.createElement("p");note.textContent=state.won?"你認出來了！本題 +"+points()+" 分":"下次再認出這張熟悉的臉。";
 el.result.append(name,note);
 const a=photo.attribution||{};
 el.creditText.textContent=[...new Set([a.artist,a.credit,a.license,a.attribution].filter(Boolean))].join(" · ");
 for(const [link,url] of [[el.creditLink,a.source||a.article],[el.licenseLink,a.licenseUrl]]){
  link.hidden=!/^https:\/\//.test(url);
  if(!link.hidden)link.href=url;else link.removeAttribute("href");
 }
 el.credits.hidden=!el.creditText.textContent&&el.creditLink.hidden;
 el.report.hidden=false;updateReport();
}
function render(){
 el.round.textContent=(state.pos+1)+"／"+state.deck.length;
 el.correct.textContent=state.correct;el.score.textContent=state.score;
 const ended=state.finished;
 el.answer.disabled=el.submit.disabled=loading||ended||!!state.choices;
 el.guessForm.hidden=ended||!!state.choices;
 el.revealMore.disabled=el.giveup.disabled=loading||ended;
 el.revealMore.hidden=el.giveup.hidden=el.potential.hidden=ended;
 if(!ended){
  const penalty=points()-points(1);
  el.potential.textContent="可得 "+points()+" 分";
  el.revealMore.textContent=state.stage===4?"看答案（本題 0 分）":(penalty?"扣 "+penalty+" 分，":"直接")+"揭露"+labels[state.stage+1];
 }
 el.next.textContent=state.pos===state.deck.length-1?"查看本回合結算 →":"下一位 →";
 el.next.hidden=el.result.hidden=!ended;
 renderChoices();renderHint();reveal();if(ended)showResult();
}
function finish(won){
 const q=question();if(loading||state.finished||!q)return;
 state.finished=true;state.won=won;state.completed++;
 if(won){state.correct++;state.score+=points();}
 const delta=won?(points()>=60?1:0):-1;
 profile.familiarity[q.id]=Math.max(-2,Math.min(2,(profile.familiarity[q.id]||0)+delta));
 write(PROFILE,profile);save();render();message(won?"答對了！":"答案是："+q.name,won?"good":"");
 el.next.focus({preventScroll:true});
}
function end(){
 el.choices.hidden=el.report.hidden=el.potential.hidden=true;
 loading=false;photoToken++;el.hintPanel.hidden=true;el.portrait.hidden=true;el.photoTag.hidden=true;el.photoMessage.hidden=false;
 el.photoMessage.textContent="這輪挑戰完成！";
 el.photoCard.hidden=true;document.querySelector(".stages").hidden=true;
 el.roundSummary.hidden=false;
 el.summaryMode.textContent=modeLabels[state.mode]+" · "+state.deck.length+" 關";
 el.summaryScore.textContent=state.score;
 el.summaryCorrect.textContent=state.correct+"／"+state.deck.length;
 el.summaryRate.textContent=Math.round(state.correct/state.deck.length*100)+"%";
 el.guessForm.hidden=true;el.revealMore.hidden=true;el.giveup.hidden=true;el.next.hidden=true;el.credits.hidden=true;
 el.result.hidden=true;
 el.summaryTitle.focus({preventScroll:true});
 el.roundSummary.scrollIntoView({block:"center",behavior:"instant"});
 message("選擇關數，再開始新回合吧！","good");
 el.round.textContent=state.deck.length+"／"+state.deck.length;el.correct.textContent=state.correct;el.score.textContent=state.score;
}
function selectPhoto(q){
 const available=[q,...(variants[q.id]||[])];
 const current=available.find(item=>item.photo===state.variant);
 const last=available.findIndex(item=>item.photo===profile.lastPhoto[q.id]);
 // An older save (no variant key) used the original. A new question starts at null.
 photo=current||(state.variant===undefined?q:available[(last+1)%available.length]);
 state.variant=photo.photo;
 if(available.length>1){profile.lastPhoto[q.id]=photo.photo;write(PROFILE,profile);}
 save();
}
function loadQuestion(){
 const q=question();if(!q){end();return;}
 remember(q.id);selectPhoto(q);
 el.roundSummary.hidden=true;el.photoCard.hidden=false;document.querySelector(".stages").hidden=false;
 const token=++photoToken;loading=true;
 el.answer.value="";el.result.hidden=el.credits.hidden=el.report.hidden=true;
 el.credits.open=el.report.open=false;el.reason.selectedIndex=0;
 el.portrait.hidden=el.photoTag.hidden=true;el.photoMessage.hidden=false;el.photoMessage.textContent="照片載入中…";
 render();message(state.finished?(state.won?"答對了！":"答案是："+q.name):state.choices?"選一次就揭曉答案。":
  state.stage===0?"先猜猜看，猜錯會多露出一個部位。":"繼續上一題，目前已露出"+labels[state.stage]+"。");
 const ready=()=>{
  if(token!==photoToken||!loading)return;
  loading=false;el.portrait.hidden=el.photoTag.hidden=false;el.photoMessage.hidden=true;render();
 };
 el.portrait.onload=ready;
 el.portrait.onerror=()=>{
  if(token!==photoToken)return;
  el.photoMessage.textContent="這張照片暫時無法載入。";message("點下方按鈕跳過，不扣分。","error");
  el.next.hidden=false;el.revealMore.hidden=el.giveup.hidden=el.guessForm.hidden=el.hintPanel.hidden=el.choices.hidden=el.potential.hidden=true;
  el.report.hidden=false;updateReport();
 };
 el.portrait.src=photo.photo;
 if(el.portrait.complete&&el.portrait.naturalWidth)ready();
}
el.guessForm.addEventListener("submit",event=>{
 event.preventDefault();const q=question();if(!q||loading||state.finished||state.choices)return;
 const answer=normalize(el.answer.value);
 if(!answer){message("先輸入人物的名字。");return;}
 if([q.name,...q.aliases].some(alias=>normalize(alias)===answer)){finish(true);return;}
 if(state.tried.includes(answer)){message("這個名字猜過了，換一個試試。");return;}
 state.tried.push(answer);
 if(state.stage===4){finish(false);return;}
 state.stage++;save();render();message("再猜一次，這次看得到"+labels[state.stage]+"了。","error");
 el.answer.select();
});
el.revealMore.addEventListener("click",()=>{
 if(loading||state.finished||!question())return;
 if(state.stage===4){finish(false);return;}
 state.stage++;save();render();message("現在揭露"+labels[state.stage]+"，答對可得 "+points()+" 分。");
});
el.giveup.addEventListener("click",()=>finish(false));
el.next.addEventListener("click",()=>{
 if(!question()||el.next.hidden)return;
 state.pos++;state.stage=0;state.hintUsed=state.initialUsed=state.finished=state.won=false;
 state.tried=[];state.choices=state.variant=null;
 save();loadQuestion();
 if(question())el.playhead.scrollIntoView({block:"start"});
});
function showTopics(visible){
 el.topicTray.hidden=!visible;
 el.browseTopics.setAttribute("aria-expanded",String(visible));
}
el.browseTopics.addEventListener("click",()=>showTopics(el.topicTray.hidden));
function startRound(){
 if(empty){location.reload();return;}
 if(!bank.length||el.startRound.disabled)return;
 if(state&&question()&&(state.pos||state.stage||state.tried.length||state.finished||state.hintUsed||state.initialUsed||state.choices)
  &&!confirm("確定重新開始？本輪進度與積分將會重設。"))return;
 showTopics(false);
 state=fresh(el.roundSize.value==="all"?0:Number(el.roundSize.value),el.quizMode.value,draftLevel,el.excludeLow.checked);
 save();showMode();loadQuestion();
 el.playhead.scrollIntoView({block:"start"});
}
for(const b of [el.restart,el.startRound,el.summaryRestart])b.addEventListener("click",startRound);
for(const b of [el.quizMode,el.roundSize,el.excludeLow])b.addEventListener("change",updateRoundOption);
for(const b of levelButtons)b.addEventListener("click",()=>{
 if(!state)return;
 draftLevel=b.dataset.level;updateRoundOption();
});
async function fetchJSON(file){
 try{const response=await fetch("./"+file+".json",{cache:"no-store"});return response.ok?await response.json():null;}catch{return null;}
}
async function init(){
 try{
  if(!draw||!window.FaceStarCatalog)throw Error("Quiz scripts unavailable");
  const [singer,actor,variety,works,regional,photos]=await Promise.all(
   ["questions","actors","variety","hints","regional-draw-policy","photo-variants"].map(fetchJSON));
  const validPhoto=path=>/^(?:photos\/[a-zA-Z0-9_-]+\.jpg|https:\/\/upload\.wikimedia\.org\/wikipedia\/commons\/[a-zA-Z0-9_./-]+\.png)$/.test(path);
  for(const [role,data] of Object.entries({singer,actor,variety})){
   const rows=Array.isArray(data?.questions)?data.questions:[];
   banks[role]=rows.filter(q=>q?.id&&q.name&&Array.isArray(q.aliases)&&validPhoto(q.photo));
   if(!banks[role].length&&role!=="variety")throw Error("No prepared photos");
   el.quizMode.querySelector('option[value="'+role+'"]').disabled=!banks[role].length;
   for(const q of banks[role])everyone.set(q.id,q);
  }
  hints=works?.entries||{};
  const fallback=Object.fromEntries(catalog.limitedIds.map(id=>[id,"limited"]));
  const rules=regional?.schemaVersion===1?regional:{};
  policy={...rules,primaryMarketsById:{...fallback,...rules.primaryMarketsById}};
  for(const [id,list] of Object.entries(photos||{})){
   if(everyone.has(id)&&Array.isArray(list))variants[id]=list.filter(p=>validPhoto(p?.photo)&&p.reveal&&p.attribution);
  }
  for(const t of topics.values()){
   const option=document.createElement("option");
   option.value=t.mode;option.textContent=t.label;option.disabled=!pool(t.mode).length;
   el.topics.append(option);
   const shortcut=document.createElement("button"), count=document.createElement("span");
   shortcut.type="button";shortcut.value=t.mode;shortcut.disabled=option.disabled;
   shortcut.textContent=t.label;
   shortcut.append(count);
   shortcut.addEventListener("click",()=>{
    el.quizMode.value=t.mode;updateRoundOption();showTopics(false);
    el.quizMode.focus({preventScroll:true});
   });
   el.topicTray.append(shortcut);
  }
  el.browseTopics.disabled=!topics.size;
  const old=read(KEY);
  // Avoid overwriting a saved question if the optional variety bank is offline.
  if(!banks.variety.length&&old?.version===1&&Array.isArray(old.deck)&&old.pos<old.deck.length&&
    (old.mode==="variety"||old.deck.some(id=>catalog.tierById?.[id]!==undefined&&!everyone.has(id)))){
   throw Error("Saved round needs the variety bank");
  }
  readHistory(old);state=restore(old);save();
  el.quizMode.value=state.mode;el.quizMode.disabled=false;
  el.roundSize.value=state.roundSize===0?"all":String(state.roundSize);
  el.roundSize.disabled=false;draftLevel=state.difficulty;el.excludeLow.checked=state.excludeLow;
  updateRoundOption();showMode();loadQuestion();
 }catch(error){
  console.error(error);empty=true;el.photoMessage.textContent="題庫暫時無法載入";
  message("題庫準備好後，點「重新載入」即可開始。");
  el.restart.textContent="重新載入";el.poolInfo.textContent="猜明星・五官挑戰";
 }
}
init();
})();
