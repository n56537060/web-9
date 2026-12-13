"""Offline routing feasibility model. Does not deploy or alter production builds.
Canonical percent-encoded, already normalized queries only; no pagination.
"""
import argparse,collections,json,math,re,sqlite3,time,urllib.parse
from pathlib import Path

def main():
 p=argparse.ArgumentParser();p.add_argument('--input',required=True);p.add_argument('--output',required=True);a=p.parse_args()
 root=Path(a.input);out=Path(a.output);out.mkdir(parents=True,exist_ok=False)
 db=sqlite3.connect('file:'+str((root/'word-boundary.sqlite').resolve())+'?mode=ro',uri=True)
 entries=[(urllib.parse.quote(k,safe=''),t) for t,k in db.execute('SELECT type,key FROM q')]
 groups=collections.defaultdict(list)
 for key,typ in entries:groups[key].append(typ)
 nodes=[];leaves=[]
 def split(prefix,keys):
  size=sum(len(groups[k]) for k in keys)
  if size<=19000:
   leaf={'prefix':prefix,'size':size,'keys':keys};leaves.append(leaf);return ('leaf',leaf)
  node={'id':len(nodes),'prefix':prefix,'size':size,'children':{},'terminal':None};nodes.append(node)
  children=collections.defaultdict(list)
  for key in keys:
   if len(key)==len(prefix):node['terminal']=split(prefix,[key])
   else:children[key[len(prefix)]].append(key)
  for ch,ks in sorted(children.items()):node['children'][ch]=split(prefix+ch,ks)
  return ('node',node)
 tree=split('',list(groups))
 # Flatten nested routers when their rules fit; terminal queries must remain exact.
 def flatten(ref):
  if ref[0]=='leaf':return
  node=ref[1]
  for child in list(node['children'].values()):flatten(child)
  while True:
   options=[(child[1]['size'],key,child[1]) for key,child in node['children'].items() if child[0]=='node' and not child[1]['terminal'] and len(node['children'])-1+len(child[1]['children'])+bool(node['terminal'])+1<=98]
   if not options:break
   _,key,child=max(options,key=lambda x:x[0]);del node['children'][key]
   for grand in child['children'].values():node['children'][grand[1]['prefix']]=grand
 flatten(tree)
 reachable=[]
 def collect(ref):
  if ref[0]=='leaf':return
  reachable.append(ref[1])
  for child in ref[1]['children'].values():collect(child)
 collect(tree);nodes=reachable
 bins=[]
 for leaf in sorted(leaves,key=lambda x:-x['size']):
  choices=[(19000-b['files']-leaf['size'],i) for i,b in enumerate(bins) if b['files']+leaf['size']<=19000]
  if choices:i=min(choices)[1]
  else:i=len(bins);bins.append({'files':0,'rules':[],'ruleBudget':0})
  leaf['site']=i;bins[i]['files']+=leaf['size']
 # Co-locate routers with assets, respecting all wildcard/placeholder rule limits.
 for node in sorted(nodes,key=lambda n:-(len(n['children'])+bool(n['terminal'])+1)):
  cost=len(node['children'])+bool(node['terminal'])+1
  assert cost<=100,('fanout',cost)
  eligible=[(b['ruleBudget'],i) for i,b in enumerate(bins) if b['ruleBudget']+cost<=100]
  if eligible:i=min(eligible)[1]
  else:i=len(bins);bins.append({'files':0,'rules':[],'ruleBudget':0})
  node['site']=i;bins[i]['ruleBudget']+=cost
 def host(site):return f'https://search-{site:03}.example.invalid'
 def target(ref):
  kind,obj=ref
  return host(obj['site'])+('/results/:type/search=' if kind=='leaf' else f"/r/{obj['id']}/:type/search=")
 for node in nodes:
  base=('/catalog/:type/search/search=' if node is tree[1] else f"/r/{node['id']}/:type/search=")
  rules=bins[node['site']]['rules']
  if node['terminal']:rules.append((base+node['prefix']+'.json',target(node['terminal'])+node['prefix']+'.json',302))
  for ch,ref in node['children'].items():
   prefix=ref[1]['prefix']
   rules.append((base+prefix+'*',target(ref)+prefix+':splat',302))
  rules.append((base+'*','/empty.json',200))
 def compile_rule(rule):
  source,dest,status=rule;parts=re.split(r'(:[A-Za-z][A-Za-z_0-9]*|\*)',source);pattern=''
  for part in parts:
   if part=='*':pattern+='(?P<splat>.*)'
   elif part.startswith(':'):pattern+='(?P<'+part[1:]+'>[^/]+)'
   else:pattern+=re.escape(part)
  return re.compile('^'+pattern+'$'),dest,status
 compiled=[[compile_rule(r) for r in b['rules']] for b in bins]
 asset_site={}
 for leaf in leaves:
  for key in leaf['keys']:
   for typ in groups[key]:asset_site[f'/results/{typ}/search={key}.json']=leaf['site']
 def resolve(path):
  site=tree[1]['site'];hops=0;trace=[]
  while hops<30:
   for rx,dest,status in compiled[site]:
    m=rx.fullmatch(path)
    if not m:continue
    for k,v in m.groupdict().items():dest=dest.replace(':'+k,v)
    if status==200:return None,hops,trace
    url=urllib.parse.urlsplit(dest);site=int(url.hostname.split('-')[1].split('.')[0]);path=url.path;hops+=1;trace.append({'site':site,'path':path});break
   else:return (site,path),hops,trace
  raise AssertionError('redirect loop')
 hist=collections.Counter();samples=[];start=time.monotonic()
 for i,(key,typ) in enumerate(entries):
  dest,hops,trace=resolve(f'/catalog/{typ}/search/search={key}.json')
  expected=f'/results/{typ}/search={key}.json'
  assert dest==(asset_site[expected],expected),(key,typ,dest)
  hist[hops]+=1
  if i%250000==0:print('verified',i,flush=True)
 for term in ['terminator','the','the matrix','harry pot','kamen mudrcu','potter a kamen','zzzzzzzzxyxyxy','ha']:
  key=urllib.parse.quote(term,safe='');dest,hops,trace=resolve('/catalog/movie/search/search='+key+'.json')
  exists=bool(dest and asset_site.get(dest[1])==dest[0])
  samples.append({'query':term,'hops':hops,'knownAsset':exists,'trace':trace})
 for i,b in enumerate(bins):
  folder=out/f'site-{i:03}';folder.mkdir()
  lines=[' '.join(map(str,r)) for r in b['rules']]
  assert len(lines)<=100 and all(len(x)<=1000 for x in lines)
  (folder/'_redirects').write_text('\n'.join(lines)+'\n',encoding='utf-8')
  (folder/'empty.json').write_text('{"metas":[]}',encoding='utf-8')
  # Candidate 404 body only: actual status remains 404, intentionally not claimed as API-compatible.
  (folder/'404.html').write_text('{"metas":[]}',encoding='utf-8')
  (folder/'_headers').write_text('/*\n  Access-Control-Allow-Origin: *\n  Content-Type: application/json\n',encoding='utf-8')
  assert b['files']+4<=20000
 with (out/'asset-locations.jsonl').open('w',encoding='utf-8') as f:
  for name,site in asset_site.items():f.write(json.dumps({'site':site,'path':name},separators=(',',':'))+'\n')
 result={'queriesVerified':len(entries),'dataSites':sum(b['files']>0 for b in bins),'totalSites':len(bins),'routerNodes':len(nodes),'rootSite':tree[1]['site'],'rulesTotal':sum(len(b['rules']) for b in bins),'maxRulesPerSite':max(len(b['rules']) for b in bins),'maxFilesIncludingSupport':max(b['files']+4 for b in bins),'redirectHistogram':dict(sorted(hist.items())),'meanRedirects':sum(k*v for k,v in hist.items())/len(entries),'verificationSeconds':time.monotonic()-start,'samples':samples,'limitations':['Canonical already-normalized encoded paths only','No pagination routes','No live Cloudflare or Stremio verification','Unknown queries that reach data sites still return 404; empty-200 fallback unresolved','Generated files are routing plan and asset inventory, not full result bodies']}
 (out/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps({k:v for k,v in result.items() if k!='samples'},ensure_ascii=False),flush=True)
if __name__=='__main__':main()
