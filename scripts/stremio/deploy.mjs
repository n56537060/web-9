import {guard} from './publication-lock.mjs';
import fs from 'node:fs/promises';
import path from 'node:path';
import {execFileSync} from 'node:child_process';
const config=JSON.parse(await fs.readFile(new URL('./sites.json',import.meta.url)));
const output=process.argv[2];
const account=process.env.CLOUDFLARE_ACCOUNT_ID,token=process.env.CLOUDFLARE_API_TOKEN;
if(!account||!token)throw Error('Cloudflare deployment credentials missing');
async function api(url,body){const r=await fetch(`https://api.cloudflare.com/client/v4/accounts/${account}/pages/projects${url}`,{method:body?'POST':'GET',headers:{Authorization:`Bearer ${token}`,'Content-Type':'application/json'},...(body?{body:JSON.stringify(body)}:{})});const value=await r.json();if(!r.ok||!value.success)throw Error(`Pages API ${r.status}: ${JSON.stringify(value.errors)}`);return value.result;}
await guard();
const existing=new Set((await api('')).map(p=>p.name));
for(const name of [...config.data,config.root])if(!existing.has(name))await api('',{name,production_branch:'main'});
// Root is deployed last, only after every data deployment succeeded.
for(const [i,name] of [...config.data,config.root].entries()){
 const dir=path.join(output,i<config.data.length?`data-${i}`:'root');
 await guard();
 execFileSync('npx',['--yes','wrangler@4.173.1','pages','deploy',dir,`--project-name=${name}`,'--branch=main'],{stdio:'inherit'});
 await guard();
}
