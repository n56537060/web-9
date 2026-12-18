import {alternateEpisode,episodeFilenames,fallbackQuery,matchPrehraj,matchesSize} from './prehraj-match.mjs';
import {prehrajClient} from './prehraj-client.mjs';

// Count fetches at the transport boundary, including the static JSON, login and retries.
function limitedFetch(send, remaining) {
  const request = (url, options) => {
    if (remaining <= 0) throw Error('Subrequest budget exhausted');
    remaining--;
    return send(url, options);
  };
  request.remaining = () => remaining;
  return request;
}

export async function extraStreams(context, streams, provider, signal, remaining = () => Infinity) {
  const sources = streams.filter(s=>s.infoHash && s.behaviorHints?.filename && s.size_label);
  const names = [...new Set(sources.map(s=>s.behaviorHints.filename))];
  if (!names.length) return {extra:[],complete:true};
  const aliases = context.episode > 0 ? episodeFilenames(names) : null;
  const matching = {...context,fileLabels:aliases?.labels};
  let complete = true;

  // Preserve input order even when responses arrive out of order.
  async function parallel(values, run) {
    const results = [];
    let cursor = 0, stop = false;
    async function next() {
      while (!stop && !signal.aborted && cursor < values.length) {
        const i = cursor++;
        try { results[i] = await run(values[i]); }
        catch { complete = false; stop = true; }
      }
    }
    await Promise.all(Array.from({length:Math.min(3,values.length)},next));
    return results;
  }

  async function search(name) {
    const data = await provider.search(name,signal);
    if (!Array.isArray(data)) throw Error('Invalid search response');
    return data.filter(item=>/^[1-9]\d{0,15}$/.test(String(item?.id)));
  }

  function select(items, criteria = matching) {
    const selected = new Map(), buckets = new Map();
    for (const stream of sources) {
      const path = stream.behaviorHints.filename;
      const size_label = stream.size_label;
      if (!buckets.has(size_label)) buckets.set(size_label,items.filter(item=>matchesSize(size_label,Number(item.size))));
      const match = matchPrehraj(criteria,{path,size_label},buckets.get(size_label));
      if (!match) continue;
      const id = String(match.id);
      if (!selected.has(id)) selected.set(id,{stream,path,match});
    }
    return selected;
  }

  // For large lists reserve enough calls to resolve matches already found.
  const items = [];
  let selected = new Map(), cursor = 0;
  while (cursor < names.length && complete && !signal.aborted) {
    const room = remaining() - selected.size;
    if (room < 2) { complete = false; break; }
    const batch = names.slice(cursor,cursor+Math.floor(room/2));
    items.push(...(await parallel(batch,search)).flat());
    cursor += batch.length;
    selected = select(items);
  }
  const attempted = new Set(names.map(name=>name.toLowerCase()));
  for (const query of [fallbackQuery(context),aliases?.query]) {
    if (selected.size || !complete || signal.aborted) break;
    if (!query || attempted.has(query)) continue;
    if (remaining() < 2) { complete = false; break; }
    attempted.add(query);
    const criteria = query === aliases?.query ? {...matching,alteredLabel:query} : matching;
    const results = (await parallel([query],search)).flat();
    items.push(...results);
    selected = select(results, criteria);
  }

  if (!selected.size && complete && !signal.aborted && remaining() > 0) {
    const match = alternateEpisode(context, aliases?.labels, items);
    if (match) selected.set(String(match.id), {match});
  }

  const extra = await parallel([...selected.keys()],async id=>{
    const {stream,path,match} = selected.get(id);
    const url = await provider.resolve(id,signal);
    if (!stream) {
      const videoSize = Number(match.size);
      const mb = videoSize / 1048576;
      const size = mb >= 1024 ? (mb/1024).toFixed(1)+' GB' : mb.toFixed(1)+' MB';
      return {name:'Přehraj.to · '+size.replace('.',','), description:match.name, url,
        behaviorHints:{videoSize,notWebReady:true}};
    }
    return {
      name:stream.name.replace(/^SKTorrent/, 'Přehraj.to'), description:match.name,
      url, behaviorHints:{filename:path,videoSize:Number(match.size),
        notWebReady:!path.toLowerCase().endsWith('.mp4')}
    };
  });
  return {extra:extra.filter(Boolean),complete:complete && !signal.aborted};
}

function listing(extra,original) {
  const now=Date.now();
  let until=now+(extra.length ? 6*3600000 : 300000);
  for (const stream of extra) {
    const expiry=Number(new URL(stream.url).searchParams.get('expires'));
    if (!Number.isSafeInteger(expiry) || expiry<=0) return;
    until=Math.min(until,expiry*1000-60000);
  }
  if(until<=now)return;
  const body=JSON.stringify({streams:[...extra,...original]});
  if(body.length>32768)return;
  return {until,body};
}

function remember(cache,path,entry) {
  if(cache.size>=128 && !cache.has(path))cache.delete(cache.keys().next().value);
  cache.set(path,entry);
}

async function readEdge(edge,key) {
  try {
    const response=await edge.match(key);
    if(!response)return;
    const until=Number(response.headers.get('X-Listing-Until'));
    const body=await response.text();
    if(Number.isSafeInteger(until) && until>Date.now() && body.length<=32768)
      return {until,body};
  } catch { /* A cache outage must not block playback. */ }
}

async function writeEdge(edge,key,{until,body}) {
  const ttl=Math.floor((until-Date.now())/1000);
  if(ttl<1)return;
  try {
    await edge.put(key,new Response(body,{headers:{
      'Cache-Control':'public, max-age='+ttl,'X-Listing-Until':String(until),
      'Content-Type':'application/json'
    }}));
  } catch { /* The in-memory entry is still usable. */ }
}

export function withPrehraj(searchWorker, hosts, send=fetch, create=prehrajClient, generation='', cacheApi) {
  const headers={'Access-Control-Allow-Origin':'*','Access-Control-Allow-Methods':'GET, HEAD, OPTIONS',
    'Cache-Control':'private, no-store'};
  const states=new WeakMap();
  return {async fetch(request,env,ctx) {
    const path=new URL(request.url).pathname;
    if (!path.startsWith('/stream/')) return searchWorker.fetch(request,env);
    if(request.method==='OPTIONS')return new Response(null,{status:204,headers});
    if(!['GET','HEAD'].includes(request.method))return new Response(null,{status:405,headers});
    const reply=(streams,status=200)=>new Response(request.method==='HEAD'?null:JSON.stringify({streams}),{
      status,headers:{...headers,'Content-Type':'application/json; charset=utf-8'}});
    const m=path.match(/^\/stream\/(movie|series)\/(vt(\d{1,2})-\d+)(-\d+-\d+)?\.json$/);
    if(!m || !hosts[m[3]] || (m[1]==='series')!==!!m[4])return reply([],404);
    const [,type,id,shard,suffix]=m;
    const movie=type==='movie';
    if(!states.has(env))states.set(env,{cache:new Map(),session:{}});
    const {cache,session}=states.get(env);
    const enabled=!!(env.PREHRAJ_TOKEN || (env.PREHRAJ_EMAIL && env.PREHRAJ_PASSWORD));
    const edge=cacheApi ?? globalThis.caches?.default;
    const key=enabled && edge && generation && new URL('/_listings/'+generation+path,request.url).href;
    const hit=({body},tier)=>new Response(request.method==='HEAD'?null:body,
      {headers:{...headers,'Content-Type':'application/json; charset=utf-8','X-Listing-Cache':tier}});
    const cached=cache.get(path);
    if(enabled && cached && cached.until>Date.now())return hit(cached,'memory');
    if(cached)cache.delete(path);
    if(key){
      const entry=await readEdge(edge,key);
      if(entry){
        remember(cache,path,entry);
        return hit(entry,'edge');
      }
    }
    // Reserve two of the 50 calls for match and put.
    const requestFetch=limitedFetch(send,key?48:49);
    let original=[];
    try {
      const endpoint=movie?'stream/movie/':'meta/series/';
      const res=await requestFetch(hosts[shard]+'/'+endpoint+id+'.json',{redirect:'manual',signal:AbortSignal.timeout(5000)});
      if(!res.ok){
        console.warn('Static stream lookup HTTP',res.status);
        return reply([],res.status===404?404:503);
      }
      const data=await res.json();
      const group=movie?data:data.meta.videos.find(v=>v.id===id+suffix);
      if(!group)return reply([],404);
      const streams=group.originalStreams ?? group.streams ?? [];
      original=streams.map(({size_label,...stream})=>stream);
      const context=movie?data.match:data.meta.match;
      if(!context || request.method==='HEAD' || !enabled)
        return reply(original);
      const client=create(env,requestFetch,session);
      const {extra,complete}=await extraStreams({...context,season:group.season,episode:group.episode,episodeTitle:group.title},streams,client,
        AbortSignal.timeout(10000),requestFetch.remaining);
      // Keep direct playback across pack boundaries and alternate encodes.
      if (!movie) {
        for (const stream of extra) stream.behaviorHints.bingeGroup = 'videoteka-prehraj-' + id;
      }
      const entry=complete && listing(extra,original);
      if(entry){
        remember(cache,path,entry);
        if(key){
          const write=writeEdge(edge,key,entry);
          if(ctx?.waitUntil)ctx.waitUntil(write);
          else await write;
        }
        return hit(entry,'miss');
      }
      return reply([...extra,...original]);
    } catch (error) {
      console.warn('Stream lookup failed',error.name);
      return reply(original,original.length?200:503);
    }
  }};
}
