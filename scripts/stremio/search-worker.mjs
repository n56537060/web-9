// Only search endpoints invoke this Function. All media and metadata remain static.
export function normalize(value){return String(value).normalize('NFD').replace(/\p{M}/gu,'').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,' ').trim();}
export function searchIndex(rows,query,skip=0){
 const q=normalize(query);if(!q)return [];
 const words=q.split(' '),matches=[];
 for(let i=0;i<rows.length;i++){
  const row=rows[i];let score=0;
  for(const name of row.names){
   if(name===q)score=Math.max(score,4);
   else if(name.startsWith(q))score=Math.max(score,3);
   else if(name.includes(q))score=Math.max(score,2);
   else if(words.every(w=>name.includes(w)))score=Math.max(score,1);
  }
  if(score)matches.push({score,i,meta:row.meta});
 }
 return matches.sort((a,b)=>b.score-a.score||a.i-b.i).slice(skip,skip+100).map(x=>x.meta);
}
const headers={'Content-Type':'application/json; charset=utf-8','Access-Control-Allow-Origin':'*','Access-Control-Allow-Methods':'GET, HEAD, OPTIONS','Cache-Control':'public, max-age=300','X-Content-Type-Options':'nosniff'};
const indices=new Map();
function json(value,status=200){return new Response(JSON.stringify(value),{status,headers:{...headers,...(status>=400?{'Cache-Control':'no-store'}:{})}});}
export default {
 async fetch(request,env){
  const url=new URL(request.url),match=url.pathname.match(/^\/catalog\/(movie|series)\/search\/(.+)\.json$/);
  if(!match)return env.ASSETS.fetch(request);
  if(request.method==='OPTIONS')return new Response(null,{status:204,headers});
  if(!['GET','HEAD'].includes(request.method))return json({error:'Method not allowed'},405);
  // Decode each parameter separately, so encoded ampersands remain part of the title.
  const params=new URLSearchParams(match[2]);
  const query=params.get('search')||'',rawSkip=params.get('skip')||'0';
  if(query.length>200||!/^\d{1,7}$/.test(rawSkip))return json({error:'Invalid search parameters'},400);
  if(!normalize(query))return json({metas:[]});
  const type=match[1];
  try{
   if(!indices.has(type)){
    const loading=env.ASSETS.fetch(new Request(new URL(`/search-index-${type}.json`,url))).then(async r=>{if(!r.ok)throw Error('Search index unavailable');return r.json();});
    indices.set(type,loading);loading.catch(()=>indices.delete(type));
   }
   const metas=searchIndex(await indices.get(type),query,Number(rawSkip));
   return request.method==='HEAD'?new Response(null,{headers}):json({metas});
  }catch{return json({error:'Search temporarily unavailable'},503);}
 }
};
