import {test} from 'node:test';
import assert from 'node:assert/strict';
import {allocatePosters} from '../poster-assets.mjs';
import {compile} from '../build.mjs';
const origins=['https://root.pages.dev','https://data.pages.dev'];
test('images spill into existing sites and capacity is enforced',()=>{
 const key='1'.repeat(64),item={key,file:`images/${key}.webp`};
 const result=allocatePosters([item],origins,[0,3],3);
 assert.equal(result[0].site,0);
 assert.throws(()=>allocatePosters([item],origins,[3,3],3),/capacity/);
 assert.throws(()=>allocatePosters([{...item,file:'../bad'}],origins,[0,0]),/path/);
});
test('episode metadata stays with its episode; missing premiere is never invented',()=>{
 const t={title_id:10,title:'Series',runtime:'42 h 26 min',available_at:'2026-01-01',thumbnail:'https://example.com/series.jpg',background:'https://example.com/wide.jpg',sources:[
 {torrent_id:'a'.repeat(40),path:'S01E01.mkv',file_index:0,season:1,episode:1,episode_title:'Pilot',episode_description:'Episode synopsis',episode_runtime:'32 min',episode_released:'2024-04-12',episode_thumbnail:'https://example.com/pilot.jpg'},
 {torrent_id:'a'.repeat(40),path:'S01E02.mkv',file_index:1,season:1,episode:2}]};
 const c=compile({schema:1,titles:[t]},{schema:1,torrents:{}},{origin:origins[0],shards:[origins[1]]});
 const meta=JSON.parse(c.sites[1].get('meta/series/vt0-10.json')).meta;
 assert.equal(meta.background,t.background);assert.equal(meta.runtime,undefined);
 const [a,b]=meta.videos;
 assert.equal(a.overview,'Episode synopsis');assert.equal(a.runtime,'32 min');assert.equal(a.released,'2024-04-12T00:00:00.000Z');assert.equal(a.thumbnail,'https://example.com/pilot.jpg');
 assert.equal(b.released,undefined);assert.equal(b.overview,undefined);assert.equal(b.thumbnail,undefined);
});
