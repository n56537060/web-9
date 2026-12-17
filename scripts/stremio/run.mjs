import fs from 'node:fs/promises';
import path from 'node:path';
import {compile,writeBuild} from './build.mjs';
import {allocatePosters,collectPosters} from './poster-assets.mjs';
const [work,output,posters]=process.argv.slice(2);
const config=JSON.parse(await fs.readFile(new URL('./sites.json',import.meta.url)));
const snapshot=JSON.parse(await fs.readFile(path.join(work,'snapshot.json')));
const options={prehraj:process.env.ENABLE_PREHRAJ==='1',origin:`https://${config.root}.pages.dev`,shards:config.data.map(n=>`https://${n}.pages.dev`)};
let result=compile(snapshot,{schema:1,torrents:{}},options),placements=[];
if(posters){
 const items=await collectPosters(work,posters);
 placements=allocatePosters(items.filter(i=>i.status==='ok'),[options.origin,...options.shards],result.sites.map(s=>s.size));
 const byTitle=new Map(placements.flatMap(p=>p.title_ids.map(id=>[Number(id),p.url])));
 for(const t of snapshot.titles)if(byTitle.has(Number(t.title_id)))t.poster=byTitle.get(Number(t.title_id));
 result=compile(snapshot,{schema:1,torrents:{}},options);
 result.summary.posters={rendered:placements.length,fallback:items.filter(i=>i.status==='fallback').length,bytes:placements.reduce((n,p)=>n+p.bytes,0)};
 result.sites[0].set('build-info.json',JSON.stringify(result.summary));
}
// Validate the WHOLE output before writing or deploying any project.
const counts=result.sites.map((s,i)=>s.size+placements.filter(p=>p.site===i).length);
if(counts.some(n=>n>20000))throw Error('Pages file limit');
for(const site of result.sites)for(const body of site.values())if(Buffer.byteLength(body)>=25*1024*1024)throw Error('Pages asset size limit');
await writeBuild(result,output);
for(const p of placements){const target=path.join(output,p.site===0?'root':`data-${p.site-1}`,p.file);await fs.mkdir(path.dirname(target),{recursive:true});await fs.copyFile(path.join(posters,p.file),target);}
console.log(JSON.stringify({...result.summary,files:counts}));
