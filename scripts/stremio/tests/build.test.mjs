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
 const t=title(12,'2026-01-01');t.sources=[{...source(0,3),season:0}];t.runtime='86 min';
 const r=compile({schema:1,titles:[t]},index,config);
 assert.equal(JSON.parse(r.sites[1].get('stream/movie/vt0-12.json')).streams[0].fileIdx,3);
 assert.equal(JSON.parse(r.sites[1].get('meta/movie/vt0-12.json')).meta.runtime,'86 min');
});

test('rich metadata is detail-only and runtime contains no rating',()=>{
 const t={...title(12,'2026-01-01'),description:'Actual synopsis',runtime:'86 min',genres:['Comedy'],cast:[{name:'Actor',url:'https://www.csfd.cz/tvurce/1/'}],directors:[{name:'Director',url:'https://www.csfd.cz/tvurce/2/'}]};
 const c=compile({schema:1,titles:[t]},index,config);
 const meta=JSON.parse(c.sites[1].get('meta/series/vt0-12.json')).meta;
 assert.equal(meta.runtime,undefined);assert.equal(meta.description,t.description);
 assert.deepEqual(meta.links.map(l=>l.category),['Genres','Cast','Directors','Hodnocen\u00ed']);
 assert.equal(meta.imdbRating,undefined);
 const preview=JSON.parse(c.sites[0].get('catalog/series/recent.json')).metas[0];
 assert.equal(preview.description,undefined);assert.equal(preview.cast,undefined);
 assert.ok(!c.sites[0].get('_worker.js').includes('Actual synopsis'));
});

test('genre catalogues preserve ordering, pagination and internal detail links',()=>{
 const genre='Komedie';
 const titles=Array.from({length:105},(_,i)=>({...title(i+1,'2026-01-01'),genres:[genre]}));
 titles.push({...title(999,'2026-01-02'),genres:['Drama']});
 const c=compile({schema:1,titles},index,config),root=c.sites[0];
 const first=JSON.parse(root.get('catalog/series/recent/genre=Komedie.json')).metas;
 assert.equal(first.length,100);assert.equal(first[0].id,'vt1-1');
 const next=root.get('catalog/series/recent/genre=Komedie&skip=100.json');
 assert.equal(next,root.get('catalog/series/recent/skip=100&genre=Komedie.json'));
 assert.equal(JSON.parse(next).metas.length,5);
 assert.deepEqual(JSON.parse(root.get('catalog/series/recent/genre=Komedie&skip=200.json')).metas,[]);
 assert.deepEqual(c.manifest.catalogs[1].extra[0].options,['Drama','Komedie']);
 const meta=JSON.parse(c.sites[2].get('meta/series/vt1-1.json')).meta;
 assert.equal(meta.links[0].url,`stremio:///discover/${encodeURIComponent(config.origin+'/manifest.json')}/series/recent?genre=Komedie`);
 assert.deepEqual(first[0].links,[meta.links[0]]);
 const overview=JSON.parse(root.get('catalog/series/recent.json')).metas.find(m=>m.id==='vt1-1');
 assert.deepEqual(overview.links,first[0].links);
});
test('source labels describe provider and familiar resolution without stored-state suffix',()=>{
 for(const [resolution,label] of [['2160p','4K'],['1080p','Full HD'],['720p','HD'],['480p','SD'],['unknown','']]){
  const stream=streamFor({...source(1,0),source_title:resolution},index);
  assert.equal(stream.name,['SKTorrent',label].filter(Boolean).join(' \u00b7 '));
  assert.equal(stream.description.split('\n').at(-1),'Seedi: 4 \u00b7 Leechi: ?');
 }
});
test('show selected file size even without a resolution',()=>{
 const name=size_label=>streamFor({...source(1,0),size_label},index).name;
 assert.equal(name('115.3 MB'),'SKTorrent · 115,3 MB');
 assert.equal(name(' 273,7 MB '),'SKTorrent · 273,7 MB');
 assert.equal(name(null),'SKTorrent');
});
test('landing page links to the current addon and official apps',()=>{
 const {sites}=compile({schema:1,titles:[title(10,'2026-01-01')]},index,config);
 const page=sites[0].get('index.html');
 const manifest=JSON.parse(sites[0].get('manifest.json'));
 assert.equal(manifest.id,'cz.videoteka.static');
 assert.equal(manifest.logo,config.origin+'/landing-assets/logo.png');
 assert.match(manifest.description,/Filmy a seriály hezky česky/);
 const logo=sites[0].get('landing-assets/logo.png');
 assert.equal(logo.readUInt32BE(16),256);
 assert.equal(logo.readUInt32BE(20),256);
 assert.ok(page.replace(/\s+/g,' ').includes('rel="icon" type="image/png" href="landing-assets/logo.png"'));
 for(const [asset] of page.matchAll(/landing-assets\/[\w.-]+/g)){
  assert.ok(sites[0].get(asset)?.length,asset);
 }
 assert.ok(page.includes('href="stremio://videoteka-stremio.pages.dev/manifest.json"'));
 assert.ok(page.includes('value="'+config.origin+'/manifest.json"'));
 assert.ok(page.includes('https://play.google.com/store/apps/details?id=com.stremio.one'));
 assert.ok(page.includes('https://www.stremio.com/downloads#ios'));
 assert.doesNotMatch(page,/\{\{|undefined/);
});
test('online sources keep episode metadata, file indices and both qualities',()=>{
 const t=title(12,'2026-01-01');
 t.sources[0].episode_title='První';
 const media=height=>({season:1,episode:1,video_id:123,height,source_title:'Test E01',
   online:'https://online1.sktorrent.eu/media/videos//h264/123_'+height+'p.mp4'});
 t.sources.push(media(480),media(720),media(720));
 const {sites}=compile({schema:1,titles:[t]},index,config);
 assert.deepEqual(JSON.parse(sites[0].get('online-ids.json')).ids,[12]);
 const [one,two]=JSON.parse(sites[1].get('meta/series/vt0-12.json')).meta.videos;
 assert.equal(one.title,'První');
 assert.equal(one.streams.length,3);
 assert.equal(one.streams[0].url,media(720).online);
 assert.equal(one.streams[1].url,media(480).online);
 assert.equal(one.streams[2].fileIdx,0);
 assert.equal(two.streams.length,1);
 assert.equal(two.streams[0].fileIdx,2);
});
