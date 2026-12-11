"""Build a complete Pages snapshot from verified, published catalogue releases."""
import argparse,gzip,hashlib,io,json,os,tempfile,urllib.request
from pathlib import Path
SOURCES={'csfd':('n56537060','web-0',20),'skt':('wynneiacovissiyabaxe88','skt-0',9)}
LIMIT=24*1024*1024

def get(url):
 h={'User-Agent':'Videoteka-catalogue'}
 if url.startswith('https://api.github.com/') and os.getenv('GH_TOKEN'):h['Authorization']='Bearer '+os.environ['GH_TOKEN']
 with urllib.request.urlopen(urllib.request.Request(url,headers=h),timeout=120) as r:return r.read()

def build(output,local=None):
 output=Path(output);output.mkdir(parents=True,exist_ok=True);assets=[];releases={};provenance={}
 for source,(owner,repo,count) in SOURCES.items():
  if local:
   directory=Path(local[source]);tag=directory.name;files={p.name:p for p in directory.iterdir() if p.is_file()}
  else:
   all_releases=json.loads(get(f'https://api.github.com/repos/{owner}/{repo}/releases?per_page=30'))
   release=next(x for x in all_releases if x['tag_name'].startswith('catalog-v1-') and not x['draft'] and not x['prerelease'])
   tag=release['tag_name'];files={a['name']:a['browser_download_url'] for a in release['assets']}
  releases[source]={'tag':tag,'repository':owner+'/'+repo,'url':f'https://github.com/{owner}/{repo}/releases/tag/{tag}'}
  manifests=sorted(n for n in files if n.endswith('.manifest.json'))
  if len(manifests)!=count:raise ValueError(f'Incomplete {source} release')
  provenance[source]=[]
  def contents(name):return files[name].read_bytes() if isinstance(files[name],Path) else get(files[name])
  for name in manifests:
   m=json.loads(contents(name));compressed=contents(name.replace('.manifest.json','.jsonl.gz'))
   if m['source']!=source or m['schema']!=1 or hashlib.sha256(compressed).hexdigest()!=m['sha256'] or len(compressed)!=m['bytes']:raise ValueError('Invalid release asset '+name)
   provenance[source].append(m);rows=0;chunks=[]
   if len(compressed)<LIMIT:
    with gzip.GzipFile(fileobj=io.BytesIO(compressed),mode='rb') as f:
     for line in f:json.loads(line);rows+=1
    chunks=[(compressed,rows)]
   else:
    buf=io.BytesIO();gz=gzip.GzipFile(fileobj=buf,mode='wb',mtime=0);size=0;n=0
    with gzip.GzipFile(fileobj=io.BytesIO(compressed),mode='rb') as f:
     for line in f:
      json.loads(line);rows+=1
      if len(line)>16*1024*1024:raise ValueError('Oversized catalogue row')
      if size+len(line)>16*1024*1024 and n:
       gz.close();chunks.append((buf.getvalue(),n));buf=io.BytesIO();gz=gzip.GzipFile(fileobj=buf,mode='wb',mtime=0);size=0;n=0
      gz.write(line);size+=len(line);n+=1
    gz.close()
    if n:chunks.append((buf.getvalue(),n))
   if rows!=m['exported']:raise ValueError('Record count mismatch')
   for part,(blob,n) in enumerate(chunks,1):
    sha=hashlib.sha256(blob).hexdigest();asset=f'data/{source}/{Path(name).name.split(".")[0]}-{part}-{sha[:16]}.jsonl.gz'
    if len(blob)>=LIMIT:raise ValueError('Asset exceeds Pages safety limit')
    target=output/asset;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(blob)
    assets.append({'name':asset,'source':source,'schema':1,'release':tag,'exported':n,'sha256':sha,'bytes':len(blob)})
 identity=json.dumps({'releases':releases,'assets':assets},sort_keys=True,separators=(',',':')).encode();version=hashlib.sha256(identity).hexdigest()
 manifest={'schema':1,'version':version,'releases':releases,'assets':assets,'counts':{source:sum(a['exported'] for a in assets if a['source']==source) for source in SOURCES}}
 (output/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
 (output/'provenance.json').write_text(json.dumps(provenance,separators=(',',':'))+'\n',encoding='utf-8')
 (output/'_headers').write_text('/manifest.json\n  Cache-Control: no-cache\n/data/*\n  Cache-Control: public, max-age=31536000, immutable\n  Content-Type: application/gzip\n',encoding='utf-8')
 (output/'index.html').write_text('<!doctype html><meta charset="utf-8"><title>Videotéka catalogue</title><h1>Videotéka catalogue</h1><p>Version '+version+'</p><a href="manifest.json">Manifest</a>',encoding='utf-8')
 print(json.dumps({'version':version,'assets':len(assets),'bytes':sum(a['bytes'] for a in assets),'counts':manifest['counts']}),flush=True);return manifest
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--output',required=True);p.add_argument('--csfd');p.add_argument('--skt');a=p.parse_args();build(a.output,{'csfd':a.csfd,'skt':a.skt} if a.csfd and a.skt else None)
