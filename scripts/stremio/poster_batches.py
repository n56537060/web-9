"""Plan bounded poster batches after catalogue linking; render on matrix workers."""
import argparse,hashlib,json,os,sys,time
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from poster_store import digest,allowed,download,image_type
from poster_svg import preferred_audio,render_svg
STYLE='variant-a-svg-v1'
def read(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def write(path,value):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(value,ensure_ascii=False,separators=(',',':')),encoding='utf-8')

def plan(snapshot,output,batch_size=500):
 if not 1<=batch_size<=1000:raise ValueError('Batch size must be 1..1000')
 output=Path(output);groups={}
 renderer=hashlib.sha256(Path(__file__).with_name('poster_svg.py').read_bytes()).hexdigest()
 for title in sorted(snapshot['titles'],key=lambda t:int(t['title_id'])):
  url=title.get('poster');rating=title.get('rating')
  if not url or type(rating) is not int or not 0<=rating<=100:continue
  if not allowed(url):continue
  year=title.get('year');audio=preferred_audio(title.get('sources',[]))
  key=digest(json.dumps([STYLE,renderer,url,rating,year,audio],separators=(',',':')))
  item=groups.setdefault(key,dict(key=key,url=url,page=title.get('url'),rating=rating,year=year,audio=audio,title_ids=[]))
  item['title_ids'].append(title['title_id'])
 items=list(groups.values());batches=[]
 # A single empty batch keeps the workflow valid for an empty poster selection.
 for start in range(0,max(1,len(items)),batch_size):
  batch=f'{start//batch_size:04d}';entries=items[start:start+batch_size]
  payload={'batch':batch,'items':entries};key=digest(json.dumps(payload,sort_keys=True))
  write(output/'batches'/f'{batch}.json',payload);batches.append({'batch':batch,'key':key})
 if len(batches)>256:raise ValueError('Poster batch count exceeds GitHub matrix limit')
 write(output/'poster-plan.json',{'schema':1,'batches':batches,'posters':len(items),'titles':sum(len(x['title_ids']) for x in items)})
 print(json.dumps({'batches':len(batches),'posters':len(items),'batchSize':batch_size}),flush=True)
 if os.environ.get('GITHUB_OUTPUT'):
  with open(os.environ['GITHUB_OUTPUT'],'a') as f:f.write('matrix='+json.dumps({'include':batches})+'\n')
 return batches

def atomic_bytes(path,data):
 from tempfile import NamedTemporaryFile
 path.parent.mkdir(parents=True,exist_ok=True)
 with NamedTemporaryFile(dir=path.parent,delete=False) as f:f.write(data);tmp=Path(f.name)
 tmp.replace(path)

def git_url(page,url):
 config=read(Path(__file__).resolve().parents[2]/'config.json')
 branches=config['branches']
 partition=int(digest(page),16) % (config['repositories']*branches)
 repo,branch=divmod(partition,branches)
 return f'https://raw.githubusercontent.com/n56537060/web-{repo+1}/part-{branch+1:04d}/posters/{digest(url)}'


def run_batch(manifest,cache,output,workers=2):
 batch=read(manifest);cache=Path(cache);output=Path(output);output.mkdir(parents=True,exist_ok=True)
 def process(item):
  started=time.monotonic();key=item['key'];raw_path=cache/'originals'/digest(item['url'])
  try:
   cached=False
   if raw_path.exists():
    raw=raw_path.read_bytes()
    try:
     image_type(raw)
     cached=True
    except ValueError:
     raw_path.unlink()
   if not cached:
    raw=download(git_url(item['page'],item['url']))
    atomic_bytes(raw_path,raw)
   data=render_svg(raw,image_type(raw),item['rating'],item['year'],item['audio'])
   target=output/'images'/f'{key}.svg'
   atomic_bytes(target,data)
   return {**item,'status':'ok','file':f'images/{key}.svg','sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data),'cached':cached,'seconds':round(time.monotonic()-started,3)}
  except Exception as e:
   print(f"Poster fallback {key[:12]}: {type(e).__name__}: {e}",flush=True)
   return {**item,'status':'fallback','error':f'{type(e).__name__}: {e}'[:300]}
 results=[]
 with ThreadPoolExecutor(max_workers=workers) as pool:
  for future in as_completed([pool.submit(process,item) for item in batch['items']]):
   results.append(future.result())
   if len(results)%50==0:print(f"Batch {batch['batch']}: {len(results)}/{len(batch['items'])}",flush=True)
 if os.environ.get('GITHUB_OUTPUT') and any(i.get('cached') is False for i in results):
  with open(os.environ['GITHUB_OUTPUT'],'a') as f:f.write('new_originals=true\n')
 results.sort(key=lambda i:i['key'])
 report={'schema':1,'batch':batch['batch'],'items':results}
 write(output/f"posters-{batch['batch']}.json",report)
 print(json.dumps({'batch':batch['batch'],'ok':sum(i['status']=='ok' for i in results),'fallback':sum(i['status']=='fallback' for i in results),'cacheHits':sum(i.get('cached',False) for i in results)}),flush=True)

if __name__=='__main__':
 p=argparse.ArgumentParser();sub=p.add_subparsers(dest='command',required=True)
 a=sub.add_parser('plan');a.add_argument('--snapshot',required=True);a.add_argument('--output',required=True);a.add_argument('--batch-size',type=int,default=500)
 a=sub.add_parser('render');a.add_argument('--manifest',required=True);a.add_argument('--cache',required=True);a.add_argument('--output',required=True)
 a=p.parse_args()
 if a.command=='plan':plan(read(a.snapshot),a.output,a.batch_size)
 else:run_batch(a.manifest,a.cache,a.output)
