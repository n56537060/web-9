import {test} from 'node:test';
import assert from 'node:assert/strict';
import worker,{normalize,searchIndex} from '../search-worker.mjs';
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
 const env={ASSETS:{fetch:async r=>{reads++;return new Response(JSON.stringify([...rows,{meta:{id:'4'},names:['tom jerry']}]))}}};
 const call=path=>worker.fetch(new Request('https://example.test'+path),env);
 let r=await call('/catalog/movie/search/search=Pok%C3%A9mon.json');
 assert.equal(r.headers.get('Access-Control-Allow-Origin'),'*');
 assert.deepEqual((await r.json()).metas.map(x=>x.id),['2','1']);
 r=await call('/catalog/movie/search/skip=0&search=Tom%20%26%20Jerry.json');
 assert.equal((await r.json()).metas[0].id,'4');assert.equal(reads,1);
 assert.equal((await call('/catalog/movie/search/search=a&skip=-1.json')).status,400);
 assert.equal((await worker.fetch(new Request('https://example.test/catalog/movie/search/search=a.json',{method:'OPTIONS'}),env)).status,204);
 await call('/catalog/movie/recent.json');assert.equal(reads,2);
});
test('failed index does not become an empty successful result and can retry',async()=>{
 let calls=0;const env={ASSETS:{fetch:async()=>++calls===1?new Response('',{status:500}):new Response(JSON.stringify(rows))}};
 const request=new Request('https://example.test/catalog/series/search/search=warrior.json');
 assert.equal((await worker.fetch(request,env)).status,503);
 assert.equal((await (await worker.fetch(request,env)).json()).metas[0].id,'3');
});
test('export includes aliases and invokes Function only on search routes',()=>{
 const c=compile({schema:1,titles:[{title_id:1,title:'Bojovník',aliases:['Warrior'],available_at:'2026',sources:[{torrent_id:'a'.repeat(40),path:'film.mkv',file_index:0,season:0,episode:0}]}]}, {schema:1,torrents:{}},{origin:'https://test.pages.dev',shards:['https://data.pages.dev']});
 const index=JSON.parse(c.sites[0].get('search-index-movie.json'));
 assert.equal(searchIndex(index,'warrior')[0].name,'Bojovník');
 assert.deepEqual(JSON.parse(c.sites[0].get('_routes.json')).include,['/catalog/movie/search/*','/catalog/series/search/*']);
 assert.equal(c.manifest.catalogs.find(x=>x.id==='search').extra[0].isRequired,true);
 assert.ok(c.sites[0].has('_worker.js'));
});
