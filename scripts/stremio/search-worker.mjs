// Only search endpoints invoke this Function. All media and metadata remain static.
export function normalize(value){return String(value).normalize('NFD').replace(/\p{M}/gu,'').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,' ').trim();}
export function hydrateIndex(data){
 const binary=atob(data.postings),bytes=Uint8Array.from(binary,c=>c.charCodeAt(0));
 return {rows:data.rows,grams:data.grams,ids:new DataView(bytes.buffer),width:data.width};
}
export function searchIndex(index,query,skip=0){
 const rows=Array.isArray(index)?index:index.rows;
 const q=normalize(query);if(!q)return [];
 const words=q.split(' '),buckets=[[],[],[],[],[]];
 let selected=null;
 if(!Array.isArray(index)){
  // Only grams within words: token order and intervening words remain unrestricted.
  for(const word of words)for(let j=0;j<=word.length-3;j++){
   const posting=index.grams[word.slice(j,j+3)];
   if(!posting)return [];
   if(!selected||posting[1]<selected[1])selected=posting;
  }
 }
 const count=selected?selected[1]:rows.length;
 for(let n=0;n<count;n++){
  const offset=selected?(selected[0]+n)*index.width:0;
  const i=selected?(index.width===2?index.ids.getUint16(offset,true):index.ids.getUint32(offset,true)):n;
  const row=rows[i];let score=0;
  for(const name of row.names){
   if(name===q)score=Math.max(score,4);
   else if(name.startsWith(q))score=Math.max(score,3);
   else if(name.includes(q))score=Math.max(score,2);
   else if(words.every(w=>name.includes(w)))score=Math.max(score,1);
  }
  if(score)buckets[score].push(row.meta);
 }
 return buckets[4].concat(buckets[3],buckets[2],buckets[1]).slice(skip,skip+100);
}
const headers={'Content-Type':'application/json; charset=utf-8','Access-Control-Allow-Origin':'*','Access-Control-Allow-Methods':'GET, HEAD, OPTIONS','Cache-Control':'public, max-age=300','X-Content-Type-Options':'nosniff'};

function json(value,status=200){return new Response(JSON.stringify(value),{status,headers:{...headers,...(status>=400?{'Cache-Control':'no-store'}:{})}});}
export function createSearchWorker(data){
 const indices={};
 return {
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
   if(!indices[type] && data[type]){
    const packed=typeof data[type]==='function'?data[type]():data[type];
    indices[type]=hydrateIndex(packed);
   }
   const metas=searchIndex(indices[type],query,Number(rawSkip));
   return request.method==='HEAD'?new Response(null,{headers}):json({metas});
  }catch{return json({error:'Search temporarily unavailable'},503);}
 }
};
}

export default createSearchWorker(/* BUNDLED_SEARCH */ {});
