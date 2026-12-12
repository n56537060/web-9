import {test} from 'node:test';
import assert from 'node:assert/strict';
import {compile} from '../build.mjs';
import {streamFor} from '../source.mjs';
const index={schema:1,torrents:{}},hash='a'.repeat(40);
const source=(episode,file_index)=>({torrent_id:hash,path:`S01E${episode}.mkv`,season:1,episode,file_index,source_title:'Pack',seeds:4});
const title=(id,date)=>({title_id:id,title:'Test '+id,available_at:date,year:2026,rating:75,url:'https://example.com/'+id,sources:[source(1,0),source(2,2)]});
const config={origin:'https://videoteka-stremio.pages.dev',shards:Array.from({length:4},(_,i)=>`https://videoteka-stremio-${i}.pages.dev`)};
test('original HTML indices work without torrent metadata; no largest-file fallback',()=>{
 assert.equal(streamFor(source(1,0),index).fileIdx,0);
 assert.equal(streamFor(source(2,2),index).fileIdx,2);
 for(const n of [undefined,null,-1,1.5,'2'])assert.equal(streamFor(source(1,n),index),null);
 assert.equal(streamFor(source(2,2),index).url,undefined);
});
test('four shards, newest first, inline episode streams and matching redirects',()=>{
 const result=compile({schema:1,titles:[title(10,'2026-01-01'),title(11,'2026-12-01')]},index,config);
 assert.equal(result.sites.length,5);
 const catalog=JSON.parse(result.sites[0].get('catalog/series/recent.json'));
 assert.deepEqual(catalog.metas.map(m=>m.id),['vt3-11','vt2-10']);
 const meta=JSON.parse(result.sites[4].get('meta/series/vt3-11.json')).meta;
 assert.deepEqual(meta.videos.map(v=>v.streams[0].fileIdx),[0,2]);
 assert.equal(meta.imdbRating,undefined);
 assert.match(result.sites[0].get('_redirects'),/vt3-\*/);
 assert.equal(result.manifest.resources[1].idPrefixes.length,4);
 assert.deepEqual(JSON.parse(result.sites[0].get('catalog/series/recent/skip=100.json')),{metas:[]});
});
test('old release aborts rather than silently publishing a partial catalogue',()=>{
 const t=title(12,'2026-01-01');delete t.sources[0].file_index;
 assert.throws(()=>compile({schema:1,titles:[t]},index,config),/Missing file indices/);
});
test('movie streams use direct file index and remain separate assets',()=>{
 const t=title(12,'2026-01-01');t.sources=[{...source(0,3),season:0}];
 const r=compile({schema:1,titles:[t]},index,config);
 assert.equal(JSON.parse(r.sites[1].get('stream/movie/vt0-12.json')).streams[0].fileIdx,3);
});
