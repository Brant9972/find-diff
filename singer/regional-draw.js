/* Caps apply in short rounds. The opt-out applies in every round. */
(function(root,factory){
 "use strict";
 const api=factory();
 if(typeof module==="object"&&module.exports)module.exports=api;
 if(root)root.FaceStarRegionDraw=api;
})(typeof window!=="undefined"?window:globalThis,function(){
 "use strict";
 function regionOf(q,policy){
  // Market is explicit per ID. Only uncatalogued new IDs use legacy name fallbacks.
  const market=policy?.primaryMarketsById?.[q.id] ?? q.primaryMarket;
  if(typeof market==="string"&&market&&market!=="unverified")return market;
  const lists=policy&&policy.lowFrequencyNames||{};
  if(Array.isArray(lists.mainland)&&lists.mainland.includes(q.name))return "mainland";
  if(Array.isArray(lists.hongkong)&&lists.hongkong.includes(q.name))return "hongkong";
  if(Array.isArray(policy?.koreanIdPrefixes)&&policy.koreanIdPrefixes.some(p=>q.id.startsWith(p)))return "korea";
  return "default";
 }
 function low(region){return region==="mainland"||region==="hongkong"||region==="limited";}
 function weightedOrder(items,policy,rng=Math.random){
  const weights=policy&&policy.weights||{};
  return items.map(q=>{
   const region=regionOf(q,policy);
   const configured=Number(weights[region]??weights.default??1);
   const weight=Number.isFinite(configured)&&configured>0?configured:1;
   const u=Math.max(1e-12,Math.min(1-1e-12,Number(rng())));
   return {id:q.id,region,key:-Math.log(u)/weight};
  }).sort((a,b)=>a.key-b.key).map(({id,region})=>({id,region}));
 }
 // A positive answer history makes this face more familiar to this device.
 function tierOf(id,catalog,history){
  const value=catalog?.tierById?.[id]??1;
  const score=history?.[id]||0;
  return Math.max(0,Math.min(2,value+(score<=-2?1:score>=2?-1:0)));
 }
 const splits={easy:[9,1,0],normal:[6,3,1],hard:[3,4,3]};
 function shuffle(items,rng){
  for(let i=items.length-1;i>0;i--){
   const j=Math.min(i,Math.floor(rng()*(i+1)));
   [items[i],items[j]]=[items[j],items[i]];
  }
  return items;
 }
 function makeDeck(items,history,limit,policy,rng=Math.random,options={}){
  const all=options.all??(limit>=items.length);
  const pool=[...new Map(items.map(q=>[q.id,q])).values()].filter(q=>!options.excludeLow||!low(regionOf(q,policy)));
  const available=new Set(pool.map(q=>q.id));
  const recent=history.slice(-150).filter(id=>available.has(id));
  const seen=new Set(recent);
  const ranked=weightedOrder(pool,policy,rng);
  if(all)return [...ranked.filter(q=>!seen.has(q.id)),...ranked.filter(q=>seen.has(q.id))].slice(0,limit).map(q=>q.id);
  const cap=options.excludeLow?0:Math.floor(limit*Math.min(.1,Math.max(0,Number(policy?.mainlandHongkongMaxShareForShortRounds??.1)||0)));
  const wanted=Math.min(limit,ranked.filter(q=>!low(q.region)).length+cap,pool.length);
  const difficulty=Object.hasOwn(splits,options.difficulty)?options.difficulty:"normal";
  const [common,regular]=splits[difficulty];
  const slots=shuffle(Array.from({length:wanted},(_,i)=>i<Math.round(common*wanted/10)?0:i<Math.round((common+regular)*wanted/10)?1:2),rng);
  // For small themes recycle the least recent group in random order. A face
  // in the last 150 can return if the preferred pool cannot fill a round.
  const older=new Set(recent.slice(0,Math.max(limit,Math.ceil(recent.length/3))));
  const rankedGroups=[[],[],[]];
  for(const q of ranked){
   q.tier=tierOf(q.id,options.catalog,options.familiarity);
   rankedGroups[!seen.has(q.id)?0:older.has(q.id)?1:2].push(q);
  }
  const chosen=[],used=new Set();
  let usedLow=0;
  function pick(group,tier,filter){
   return group.find(q=>!used.has(q.id)&&(!low(q.region)||usedLow<cap)&&filter(q.tier,tier));
  }
  for(const tier of slots){
   let next;
   for(const group of rankedGroups){
    next=pick(group,tier,(a,b)=>a===b)||
         pick(group,tier,(a,b)=>a<2&&Math.abs(a-b)===1)||
         pick(group,tier,a=>a<2||difficulty!=="easy");
    if(next)break;
   }
   if(!next)next=pick(ranked,tier,()=>true);
   if(!next)break;
   chosen.push(next.id);used.add(next.id);if(low(next.region))usedLow++;
  }
  return chosen;
 }
 return {regionOf,low,weightedOrder,makeDeck,tierOf};
});
