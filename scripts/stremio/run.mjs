import fs from 'node:fs/promises';
import path from 'node:path';
import {compile,writeBuild} from './build.mjs';
const [work,output]=process.argv.slice(2);
const config=JSON.parse(await fs.readFile(new URL('./sites.json',import.meta.url)));
const snapshot=JSON.parse(await fs.readFile(path.join(work,'snapshot.json')));
const result=compile(snapshot,{schema:1,torrents:{}},{origin:`https://${config.root}.pages.dev`,shards:config.data.map(n=>`https://${n}.pages.dev`)});
// Validate the WHOLE output before writing or deploying any project.
for(const site of result.sites){if(site.size>20000)throw Error('Pages file limit');for(const body of site.values())if(Buffer.byteLength(body)>=25*1024*1024)throw Error('Pages asset size limit');}
await writeBuild(result,output);
console.log(JSON.stringify({...result.summary,files:result.sites.map(s=>s.size)}));
