import {createHash} from 'node:crypto';
import fs from 'node:fs/promises';
import path from 'node:path';
// Keep image placement stable; spill into another existing site only at its file limit.
export function allocatePosters(items,origins,counts,limit=19990){
 const assigned=[];
 for(const item of [...items].sort((a,b)=>a.key.localeCompare(b.key))){
  if(!/^[a-f0-9]{64}$/.test(item.key)||item.file!==`images/${item.key}.svg`)throw Error('Invalid poster path');
  let site=Number.parseInt(item.key.slice(0,8),16)%origins.length;
  if(counts[site]>=limit)site=counts.indexOf(Math.min(...counts));
  if(counts[site]>=limit)throw Error('Poster files exceed existing Pages capacity');
  counts[site]++;assigned.push({...item,site,url:`${origins[site]}/${item.file}`});
 }
 return assigned;
}
export async function collectPosters(work,directory){
 const plan=JSON.parse(await fs.readFile(path.join(work,'poster-plan.json'))),items=[],seen=new Set();
 for(const {batch} of plan.batches){
  const expected=JSON.parse(await fs.readFile(path.join(work,'batches',`${batch}.json`)));
  const report=JSON.parse(await fs.readFile(path.join(directory,`posters-${batch}.json`)));
  if(report.schema!==1||report.batch!==batch||report.items.length!==expected.items.length)throw Error('Incomplete poster batch '+batch);
  const lookup=new Map(expected.items.map(i=>[i.key,i]));
  for(const item of report.items){
   const e=lookup.get(item.key);
   if(!e||seen.has(item.key)||JSON.stringify(e.title_ids)!==JSON.stringify(item.title_ids)||e.url!==item.url||e.rating!==item.rating||e.year!==item.year||e.audio!==item.audio)throw Error('Unexpected poster result');
   seen.add(item.key);
   if(item.status==='ok'){
    if(!/^[a-f0-9]{64}$/.test(item.key)||item.file!==`images/${item.key}.svg`)throw Error('Invalid poster path');
    const data=await fs.readFile(path.join(directory,item.file));
    if(data.length!==item.bytes||data.length>=25*1024*1024||createHash('sha256').update(data).digest('hex')!==item.sha256)throw Error('Poster checksum mismatch');
   }else if(item.status!=='fallback')throw Error('Invalid poster status');
   items.push(item);
  }
 }
 if(items.length!==plan.posters)throw Error('Incomplete poster output');
 return items;
}
