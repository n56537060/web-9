import {readFileSync} from 'node:fs';
import {normalize} from './search-worker.mjs';
import fs from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {streamFor} from './source.mjs';
const HEADERS='/*\n  Access-Control-Allow-Origin: *\n  Access-Control-Allow-Methods: GET, HEAD, OPTIONS\n  Cache-Control: public, max-age=300\n  X-Content-Type-Options: nosniff\n';
const escape=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function metaFor(t,id,type){
 return {id,type,name:t.title,poster:t.poster||undefined,posterShape:'poster',genres:t.genres||[],releaseInfo:t.year?String(t.year):undefined,
 description:[t.rating==null?'ČSFD: bez hodnocení':`ČSFD: ${t.rating} %`,(t.genres||[]).join(' · '),'Zdroje z uloženého katalogu SKTorrent.'].join('\n'),
 links:[{name:'ČSFD',category:'Informace',url:t.url}]};
}
export function compile(snapshot,index,{origin,shards}){
 if(snapshot.schema!==1||index.schema!==1)throw Error('Unsupported schema');
 if(!Array.isArray(shards)||shards.length<1||shards.length>40)throw Error('Expected 1..40 data sites');
 for(const endpoint of [origin,...shards])if(!/^https:\/\/[a-z0-9-]+\.pages\.dev$/.test(endpoint))throw Error('Expected isolated Pages origin');
 const sites=[new Map(),...shards.map(()=>new Map())],catalogs={movie:[],series:[]};const search={movie:[],series:[]};let omitted=0,streams=0,videos=0;
 const put=(site,url,data)=>{if(sites[site].has(url))throw Error('Duplicate asset '+url);sites[site].set(url,JSON.stringify(data));};
 const sorted=[...snapshot.titles].sort((a,b)=>b.available_at.localeCompare(a.available_at)||Number(a.title_id)-Number(b.title_id));
 for(const t of sorted){
  if(!Number.isSafeInteger(Number(t.title_id)))throw Error('Invalid title ID');
  const shard=Number(t.title_id)%shards.length,id=`vt${shard}-${t.title_id}`;
  const groups=new Map();
  for(const s of [...t.sources].sort((a,b)=>(b.seeds??-1)-(a.seeds??-1)||a.torrent_id.localeCompare(b.torrent_id))){
   const stream=streamFor(s,index);if(!stream){omitted++;continue;}
   const key=`${s.season}:${s.episode}`;let g=groups.get(key);
   if(!g){g={season:Number(s.season),episode:Number(s.episode),title:s.episode_title,streams:[]};groups.set(key,g);}
   if(!g.streams.some(x=>x.infoHash===stream.infoHash&&x.fileIdx===stream.fileIdx)){g.streams.push(stream);streams++;}
  }
  if(!groups.size)continue;
  const type=[...groups.values()].some(g=>g.episode>0)?'series':'movie',meta=metaFor(t,id,type);
  if(type==='series'){
   meta.videos=[...groups.values()].filter(g=>g.episode>0).sort((a,b)=>a.season-b.season||a.episode-b.episode).map(g=>({id:`${id}-${g.season}-${g.episode}`,title:g.title||`S${String(g.season).padStart(2,'0')}E${String(g.episode).padStart(2,'0')}`,season:g.season,episode:g.episode,streams:g.streams,available:true}));
   videos+=meta.videos.length;
  }else{
   put(shard+1,`stream/movie/${id}.json`,{streams:[...groups.values()].flatMap(g=>g.streams)});videos++;
  }
  put(shard+1,`meta/${type}/${id}.json`,{meta});
  catalogs[type].push(metaFor(t,id,type));
  search[type].push({meta:{id,type,name:t.title,poster:t.poster||undefined,releaseInfo:t.year?String(t.year):undefined},names:[...new Set([t.title,...(t.aliases||[])].map(normalize))]});
 }
 const manifest={id:'cz.videoteka.static',version:'1.1.0',name:'Videotéka',description:'Katalog ČSFD titulů a torrentových zdrojů. Bez přihlášení ke SKTorrentu. Novinky jsou řazené podle dostupnosti.',
 types:['movie','series'],resources:['catalog',{name:'meta',types:['movie','series'],idPrefixes:shards.map((_,i)=>`vt${i}-`)},{name:'stream',types:['movie'],idPrefixes:shards.map((_,i)=>`vt${i}-`)}],
 catalogs:['movie','series'].map(type=>({type,id:'recent',name:type==='movie'?'Videotéka: nejnovější filmy':'Videotéka: nejnovější seriály',extra:[{name:'skip',isRequired:false}]})),behaviorHints:{adult:false,p2p:true}};
 manifest.catalogs.push(...['movie','series'].map(type=>({type,id:'search',name:'Videotéka',extra:[{name:'search',isRequired:true},{name:'skip',isRequired:false}]})));
 for(const type of ['movie','series'])put(0,`search-index-${type}.json`,search[type]);
 sites[0].set('_worker.js',readFileSync(new URL('./search-worker.mjs',import.meta.url),'utf8').replaceAll('export function ', 'function '));
 put(0,'_routes.json',{version:1,include:['/catalog/movie/search/*','/catalog/series/search/*'],exclude:[]});
 put(0,'manifest.json',manifest);
 for(const type of ['movie','series']){
  const items=catalogs[type];put(0,`catalog/${type}/recent.json`,{metas:items.slice(0,100)});
  for(let skip=0;skip<=items.length+100;skip+=100)put(0,`catalog/${type}/recent/skip=${skip}.json`,{metas:items.slice(skip,skip+100)});
 }
 sites[0].set('_redirects',shards.flatMap((host,i)=>[`/meta/:type/vt${i}-* ${host}/meta/:type/vt${i}-:splat 302`,`/stream/movie/vt${i}-* ${host}/stream/movie/vt${i}-:splat 302`]).join('\n')+'\n');
 const summary={schema:1,catalogueVersion:snapshot.catalogueVersion,movies:catalogs.movie.length,series:catalogs.series.length,videos,streams,omittedUnverifiedSources:omitted};
 if(omitted)throw Error(`Missing file indices for ${omitted} source rows; regenerate the SKTorrent release`);
 put(0,'build-info.json',summary);
 sites[0].set('index.html',`<!doctype html><html lang="cs"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Videotéka pro Stremio</title><style>body{margin:0;background:#111318;color:#eee;font:18px/1.6 system-ui}main{max-width:680px;margin:12vh auto;padding:24px}small{color:#c3a979;letter-spacing:.15em}h1{font-size:clamp(36px,7vw,60px);line-height:1.1}p{color:#bec2cb}a{color:inherit}.install{display:inline-block;background:#e8ddc4;color:#171717;border-radius:12px;padding:14px 22px;text-decoration:none;font-weight:650}code{overflow-wrap:anywhere;font-size:13px}.note{border-top:1px solid #34363c;margin-top:36px;padding-top:20px;font-size:15px}</style><main><small>KATALOG FILMŮ A SERIÁLŮ</small><h1>Videotéka<br>ve Stremiu.</h1><p>${summary.movies} filmů · ${summary.series} seriálů · ${summary.videos} filmů a epizod s ověřeným souborem. Od nejnovějších.</p><a class="install" href="stremio://${escape(origin.slice(8))}/manifest.json">Nainstalovat do Stremia</a><p>Nebo v doplňcích vlož adresu:<br><code>${escape(origin)}/manifest.json</code></p><div class="note"><p>Stávající videotéku tento doplněk nemění. Nevyžaduje účet SKTorrentu. Video přehrává a stahuje aplikace Stremio; její klient musí podporovat torrenty a použitý formát. Statický doplněk nepřevádí HDR ani zvuk.</p><p>Hledání ve Stremiu podporuje české i původní názvy bez ohledu na diakritiku. Počty seedů jsou z uloženého katalogu a nezaručují dostupnost.</p><a href="build-info.json">Informace o exportu</a></div></main></html>`);
 for(const site of sites){site.set('_headers',HEADERS);site.set('404.html','<!doctype html><meta charset="utf-8"><title>Nenalezeno</title>Nenalezeno');}
 return {sites,summary,manifest};
}
export async function writeBuild(compiled,directory){
 await fs.mkdir(directory,{recursive:true});
 if((await fs.readdir(directory)).length)throw Error('Output must be empty; choose a fresh build directory');
 for(const [i,site] of compiled.sites.entries()){
  if(site.size>20000)throw Error('Pages file limit');
  for(const [name,body] of site){if(Buffer.byteLength(body)>=25*1024*1024)throw Error('Pages asset size limit');const file=path.join(directory,i===0?'root':`data-${i-1}`,name);await fs.mkdir(path.dirname(file),{recursive:true});await fs.writeFile(file,body);}
 }
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 const [snapshot,index,output,origin,...shards]=process.argv.slice(2);
 const result=compile(JSON.parse(await fs.readFile(snapshot,'utf8')),JSON.parse(await fs.readFile(index,'utf8')),{origin,shards});await writeBuild(result,output);console.log(JSON.stringify({...result.summary,files:result.sites.map(s=>s.size)}));
}
