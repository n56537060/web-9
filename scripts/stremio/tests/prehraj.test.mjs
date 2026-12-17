import {test} from 'node:test';
import assert from 'node:assert/strict';
import {compile} from '../build.mjs';
import {matchesSize,matchPrehraj} from '../prehraj-match.mjs';
import {prehrajClient} from '../prehraj-client.mjs';
const context={title:'Zkouška',year:2026};
const source={path:'Zkouška (2026).mkv',size_label:'1.0 GB',file_index:0,
  torrent_id:'a'.repeat(40),season:0,episode:0,source_title:'1080p'};
const file=(name,id=1,size=1073741824)=>({name,id,size});
const movie={...context,title_id:1,available_at:'2026-01-01',sources:[source]};
const series={...movie,title_id:2,sources:[{...source,season:1,episode:2,match_method:'range',path:'Zkouška S01E02.mkv'}]};
test('binary sizes, comma, unit and invalid data',()=>{
  assert.equal(matchesSize('4,4 GB',4776453634),true);
  assert.equal(matchesSize('790.2 MB',828584755),true);
  assert.equal(matchesSize('1 GB',1e9),false);
  for(const label of [null,'','0 GB','3.5 TB'])assert.equal(matchesSize(label,1),false);
});
test('exact filename wins over stem, then metadata, then first API hit',()=>{
  const a=file('Zkouška (2026) CZ',1),b=file('Zkouška 2026 EN',2,1073741850);
  const c=file('Zkouška (2026)',3),d=file(source.path,4);
  for(const [items,id] of [[[a,b],1],[[b,a],2],[[a,b,c],3],[[a,c,d],4],[[d,c],4]])
    assert.equal(matchPrehraj(context,source,items).id,id);
  for(const item of [file(source.path,5,2000000000),file('Zkouška 2025'),file('Zkouška 2 2026'),file('Zkouška 2026 teaser')])
    assert.equal(matchPrehraj(context,source,[item]),null);
});
test('episode rejects conflicting numbers, packs and other series',()=>{
  const s=series.sources[0];
  for(const name of ['Zkouška S02E02','Zkouška S01E03','Zkouška S01E02-04','Zkouška S01E02E03','Jiná S01E02'])
    assert.equal(matchPrehraj({...context,...s},s,[file(name)]),null);
  assert.equal(matchPrehraj({...context,...s},s,[file('Zkouska S01E02 CZ')]).id,1);
});
test('real compiled Worker serves both types, returns direct CDN links and preserves torrents',async t=>{
  const origin='https://test.pages.dev',shards=['https://test-data.pages.dev'];
  const {sites,manifest}=compile({schema:1,titles:[movie,series]},{schema:1},{origin,shards,prehraj:true});
  assert.deepEqual(manifest.resources.find(r=>r.name==='stream').types,['movie','series']);
  assert.ok(!sites[0].get('_redirects').includes('/stream/'));
  assert.ok(!JSON.parse(sites[1].get('meta/series/vt0-2.json')).meta.videos[0].streams);
  const real=globalThis.fetch;
  t.after(()=>{globalThis.fetch=real;});
  let searches=0,downloads=0,limit=false;
  globalThis.fetch=async input=>{
    const url=new URL(input);
    if(url.origin===shards[0])return new Response(sites[1].get(url.pathname.slice(1)));
    assert.equal(url.origin,'https://prehrajto.cz');
    if(url.pathname.endsWith('/search')){
      searches++;
      if(limit)return new Response('limited',{status:429});
      return Response.json({code:200,payload:{data:[file(url.searchParams.get('phrase'))]}});
    }
    assert.equal(url.pathname,'/api/v2/videos/1/download');
    downloads++;
    return Response.json({code:200,payload:{data:{download_link:'https://test.premiumcdn.net/test'}}});
  };
  const code=sites[0].get('_worker.js');
  const worker=(await import('data:text/javascript;base64,'+Buffer.from(code).toString('base64'))).default;
  const env={PREHRAJ_TOKEN:'test-only'};
  const get=path=>worker.fetch(new Request(new URL(path,origin)),env);
  for(const path of ['/stream/movie/vt0-1.json','/stream/series/vt0-2-1-2.json']){
    const {streams}=await (await get(path)).json();
    assert.equal(streams.length,2);
    assert.equal(streams[1].fileIdx,0);
    for(const source of streams)assert.equal(source.name.includes('odvozené číslování'),path.includes('/series/'));
    assert.equal(streams[1].size_label,undefined);
    assert.equal(downloads,searches);
    assert.equal(streams[0].url,'https://test.premiumcdn.net/test');
  }
  limit=true;
  for(let i=0;i<2;i++)assert.equal((await (await get('/stream/movie/vt0-1.json')).json()).streams.length,1);
  assert.equal(searches,3);
  assert.equal(downloads,2);
});
test('account session renewed once on 401',async()=>{
  let calls=0;
  const client=prehrajClient({PREHRAJ_EMAIL:'test',PREHRAJ_PASSWORD:'test'},async(url,init)=>{
    calls++;
    if(url==='https://prehraj.to/')return new Response('',{headers:{'Set-Cookie':'access_token=test; Path=/'}});
    if(calls===2)return new Response('',{status:401});
    return Response.json({code:200,payload:{data:[]}});
  });
  assert.deepEqual(await client.search('test'),[]);
  assert.equal(calls,4);
});

import {withPrehraj,extraStreams} from '../prehraj-streams.mjs';
function torrent(n){
  return {infoHash:hashFor(n),name:'SKTorrent',size_label:'1 GB',
    behaviorHints:{filename:'Zkouška (2026) '+n+'.mkv'}};
}
function hashFor(n){return String(n).padStart(40,'0');}
test('at most three in flight, one search per filename and one resolution per ID, stable order',async()=>{
  let active=0,peak=0,searches=0,links=0;
  async function wait(ms){
    active++;peak=Math.max(active,peak);
    await new Promise(resolve=>setTimeout(resolve,ms));active--;
  }
  const provider={
    async search(name){ searches++;const id=Number(name.at(-5));await wait(id===1?25:1);return [file(name,id)]; },
    async resolve(id){links++;await wait(1);return 'https://test.premiumcdn.net/'+id;}
  };
  const {extra,complete}=await extraStreams(context,[1,2,3,4,2].map(torrent),provider,new AbortController().signal);
  assert.equal(peak,3);assert.equal(searches,4);assert.equal(links,4);assert.ok(complete);
  assert.deepEqual(extra.map(s=>s.url.at(-1)),['1','2','3','4']);
});
test('49 calls including static content, login and renewal; partial results never cached',async()=>{
  let calls=0,expired=true;
  const send=async(url,options)=>{
    calls++;
    if(url.includes('data.pages.dev'))return Response.json({match:context,streams:Array.from({length:68},(_,i)=>torrent(i+1))});
    if(url==='https://prehraj.to/')return new Response('',{headers:{'Set-Cookie':'access_token=test; Path=/'}});
    if(expired){expired=false;return new Response('',{status:401});}
    if(url.includes('/search?')){
      const name=new URL(url).searchParams.get('phrase');
      return Response.json({code:200,payload:{data:[file(name,parseInt(name.split(' ').at(-1)))]}});
    }
    return Response.json({code:200,payload:{data:{download_link:'https://test.premiumcdn.net/v?expires=2100000000'}}});
  };
  const worker=withPrehraj(null,['https://data.pages.dev'],send);
  const env={PREHRAJ_EMAIL:'test',PREHRAJ_PASSWORD:'test'};
  for(let n=1;n<=2;n++){
    const response=await worker.fetch(new Request('https://test.pages.dev/stream/movie/vt0-1.json'),env);
    const {streams}=await response.json();
    assert.equal(calls,49*n);assert.equal(streams.filter(s=>s.infoHash).length,68);
    assert.ok(streams.some(s=>s.url));
  }
});
test('cache hit skips all requests, expires before signed URL and is scoped to bindings',async t=>{
  const clock=Date.now;
  let now=clock(),calls=0;
  Date.now=()=>now;t.after(()=>{Date.now=clock;});
  const send=async()=>{calls++;return Response.json({match:context,streams:[torrent(1)]});};
  const worker=withPrehraj(null,['https://data.pages.dev'],send,()=>({
    search:async name=>[file(name)],resolve:async()=>'https://test.premiumcdn.net/v?expires='+Math.floor(now/1000+120)
  }));
  const env={PREHRAJ_TOKEN:'demo'};
  const get=async e=>(await worker.fetch(new Request('https://test.pages.dev/stream/movie/vt0-1.json'),e)).json();
  const first=await get(env);assert.equal(first.streams.length,2);
  assert.deepEqual(await get(env),first);assert.equal(calls,1);
  assert.equal((await get({})).streams.length,1);assert.equal(calls,2);
  now+=61000;await get(env);assert.equal(calls,3);
});

test('edge survives cold starts, respects expiry, release boundaries and private responses',async t=>{
  let now=Date.now(),calls=0,reads=0;
  const clock=Date.now;
  Date.now=()=>now;t.after(()=>{Date.now=clock;});
  const entries=new Map(),pending=[];
  const edge={match:key=>{reads++;return entries.get(key)?.clone();},put:(k,v)=>entries.set(k,v)};
  const send=async()=>{calls++;return Response.json({match:context,streams:[torrent(1)]});};
  const worker=(generation='one')=>withPrehraj(null,['https://data.pages.dev'],send,()=>({
    search:async name=>[file(name)],resolve:async()=>'https://test.premiumcdn.net/v?expires='+Math.floor(now/1000+120)
  }),generation,edge);
  const env={PREHRAJ_TOKEN:'demo'};
  const get=(w,e=env)=>w.fetch(new Request('https://test.pages.dev/stream/movie/vt0-1.json'),e,{waitUntil:p=>pending.push(p)});
  const first=await get(worker());await Promise.all(pending);
  assert.equal(first.headers.get('X-Listing-Cache'),'miss');
  const second=worker(),hit=await get(second);
  assert.equal(hit.headers.get('X-Listing-Cache'),'edge');
  assert.equal(hit.headers.get('Cache-Control'),'private, no-store');
  assert.deepEqual(await hit.json(),await first.json());
  assert.equal((await get(second)).headers.get('X-Listing-Cache'),'memory');
  assert.equal(calls,1);assert.equal(reads,2);
  assert.equal((await (await get(worker(),{})).json()).streams.length,1);
  assert.equal((await get(worker('two'))).headers.get('X-Listing-Cache'),'miss');
  now+=61000;
  assert.equal((await get(second)).headers.get('X-Listing-Cache'),'miss');
  assert.equal(calls,4);
  edge.match=edge.put=async()=>{throw Error('offline');};
  assert.equal((await (await get(worker())).json()).streams.length,2);
});

test('static fetch uses manual redirects and never follows a redirect',async()=>{
  let mode;
  const worker=withPrehraj(null,['https://data.pages.dev'],async(url,options)=>{
    mode=options.redirect;
    return Response.redirect('https://example.org/');
  });
  const result=await worker.fetch(new Request('https://test.pages.dev/stream/movie/vt0-1.json'),{});
  assert.equal(mode,'manual');
  assert.equal(result.status,503);
});

test('remove only diacritics from the API query and prefer the original episode title',async()=>{
  const path='Malá mořská víla_S01E01_Skvělý Sebastian.mkv';
  const client=prehrajClient({PREHRAJ_TOKEN:'test'},async url=>{
    assert.equal(new URL(url).searchParams.get('phrase'),'Mala morska vila_S01E01_Skvely Sebastian.mkv');
    return Response.json({code:200,payload:{data:[
      file('Malá mořská víla S01E01 - Pohádková velryba',1),
      file('Malá mořská víla S01E01 Skvělý Sebastian',2)
    ]}});
  });
  const result=matchPrehraj({title:'Malá mořská víla',season:1,episode:1},
    {path,size_label:'1.0 GB'},await client.search(path));
  assert.equal(result.id,2);
});
test('remapped episodes require a matching filename even with matching local codes',()=>{
  const path='Test S01E01 Zacatek cesty.mkv';
  const result=matchPrehraj({title:'Test',season:8,episode:91},{path,size_label:'1 GB'},
    [file('Test S01E01 Jiný díl',1),file('Test S01E01 Začátek cesty',2)]);
  assert.equal(result.id,2);
});
