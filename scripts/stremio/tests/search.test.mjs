import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createSearchWorker,hydrateIndex,normalize,searchIndex} from '../search-worker.mjs';
import {packIndex} from '../search-index.mjs';
import {compile} from '../build.mjs';
const rows=[{meta:{id:'1'},names:['pokemon film']},{meta:{id:'2'},names:['pokemon','pocket monsters']},{meta:{id:'3'},names:['bojovnik','warrior']}];
test('diacritics, aliases, relevance and empty search',()=>{
 assert.equal(normalize('  POKÉMON! '),'pokemon');
 assert.deepEqual(searchIndex(rows,'Pokémon').map(x=>x.id),['2','1']);
 assert.equal(searchIndex(rows,'monsters pocket')[0].id,'2');
 assert.equal(searchIndex(rows,'Warrior')[0].id,'3');
 assert.deepEqual(searchIndex(rows,' '),[]);
 assert.deepEqual(searchIndex(rows,'absent'),[]);
 assert.equal(searchIndex(rows,'pokemon',1)[0].id,'1');
});
test('search results bounded to 100 and pagination stable',()=>{
 const many=Array.from({length:250},(_,i)=>({meta:{id:String(i)},names:['film']}));
 assert.equal(searchIndex(many,'film').length,100);
 assert.equal(searchIndex(many,'film',100)[0].id,'100');
 assert.equal(searchIndex(many,'film',250).length,0);
});
test('protocol, CORS, encoded ampersands, asset reuse and static fallback',async()=>{
 let reads=0;
 const worker=createSearchWorker({movie:packIndex([...rows,{meta:{id:'4'},names:['tom jerry']}])});
 const env={ASSETS:{fetch:async r=>{reads++;return new Response(JSON.stringify([...rows,{meta:{id:'4'},names:['tom jerry']}]))}}};
 const call=path=>worker.fetch(new Request('https://example.test'+path),env);
 let r=await call('/catalog/movie/search/search=Pok%C3%A9mon.json');
 assert.equal(r.headers.get('Access-Control-Allow-Origin'),'*');
 assert.deepEqual((await r.json()).metas.map(x=>x.id),['2','1']);
 r=await call('/catalog/movie/search/skip=0&search=Tom%20%26%20Jerry.json');
 assert.equal((await r.json()).metas[0].id,'4');assert.equal(reads,0);
 assert.equal((await call('/catalog/movie/search/search=a&skip=-1.json')).status,400);
 assert.equal((await worker.fetch(new Request('https://example.test/catalog/movie/search/search=a.json',{method:'OPTIONS'}),env)).status,204);
 await call('/catalog/movie/recent.json');assert.equal(reads,1);
});
test('packed search preserves scan results, short queries, token order and pagination',()=>{
 const fixture=[...rows,{meta:{id:'4'},names:['alpha beta gamma','other alias']},
 ...Array.from({length:350},(_,i)=>({meta:{id:String(i+5)},names:[`film ${i} pokemon`,i%2?'abc def xyz':'abcdef']}))];
 const index=hydrateIndex(packIndex(fixture));
 for(const q of ['a','po','mon','mon film','gamma alpha','alpha alias','abc xyz','xyz abc','def','absent','',...fixture.flatMap(r=>r.names.flatMap(n=>[n,n.slice(1,5)]))]){
  for(const skip of [0,1,100,300])assert.deepEqual(searchIndex(index,q,skip),searchIndex(fixture,q,skip),q);
 }
});
test('posting IDs support both sides of uint16 boundary',()=>{
 for(const count of [65536,65537]){
  const fixture=Array.from({length:count},(_,i)=>({meta:{id:i},names:i===count-1?['unique']:[]}));
  const packed=packIndex(fixture);assert.equal(packed.width,count===65536?2:4);
  assert.equal(searchIndex(hydrateIndex(packed),'unique')[0].id,count-1);
 }
});
test('export includes aliases and invokes Function only on search routes',async()=>{
 const c=compile({schema:1,titles:[{title_id:1,title:'Bojovník',aliases:['Warrior'],available_at:'2026',sources:[{torrent_id:'a'.repeat(40),path:'film.mkv',file_index:0,season:0,episode:0}]}]}, {schema:1,torrents:{}},{origin:'https://test.pages.dev',shards:['https://data.pages.dev']});
 const emitted=await import('data:text/javascript;base64,'+Buffer.from(c.sites[0].get('_worker.js')).toString('base64'));
 const response=await emitted.default.fetch(new Request('https://test.pages.dev/catalog/movie/search/search=warrior.json'),{ASSETS:{fetch(){throw Error('Search must not fetch assets');}}});
 assert.equal((await response.json()).metas[0].id,'vt0-1');
 assert.equal(c.sites[0].has('search-index-movie.json'),false);
 assert.deepEqual(JSON.parse(c.sites[0].get('_routes.json')).include,['/catalog/movie/search/*','/catalog/series/search/*']);
 assert.equal(c.manifest.catalogs.find(x=>x.id==='search').extra[0].isRequired,true);
 assert.ok(c.sites[0].has('_worker.js'));
});

test('trigram data is initialized only on the first search of each type',async()=>{
 const loads=[];
 const load=type=>()=>{loads.push(type);return packIndex(rows);};
 const worker=createSearchWorker({movie:load('movie'),series:load('series')});
 const get=path=>worker.fetch(new Request('https://example.test'+path),{ASSETS:{fetch:async()=>new Response('{}')}});
 await get('/stream/movie/vt0-1.json');
 await get('/catalog/series/search/search=.json');
 assert.deepEqual(loads,[]);
 for(const type of ['movie','movie','series']){
  const result=await get('/catalog/'+type+'/search/search=pokemon.json');
  assert.equal((await result.json()).metas.length,2);
  if(type==='movie')assert.deepEqual(loads,['movie']);
 }
 assert.deepEqual(loads,['movie','series']);
});
