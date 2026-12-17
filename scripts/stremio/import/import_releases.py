"""Import verified release assets into a dedicated PostgreSQL database through psql."""
import argparse,gzip,hashlib,json,re,subprocess,tempfile
from pathlib import Path

def codes(text):
 out=set()
 for m in re.finditer(r'(?i)(?<![A-Za-z0-9])S(\d{1,2})[ ._-]*E(\d{1,3})(?:([ ._-]*)E(\d{1,3}))?',text):
  season,start=int(m[1]),int(m[2]);end=int(m[4]) if m[4] else start
  if start<=end<=start+100:
   out.update((season,n) for n in (range(start,end+1) if m[3] and '-' in m[3] else {start,end}))
 for m in re.finditer(r'(?i)(?<![A-Za-z0-9])(\d{1,2})x(\d{1,3})\b',text):out.add((int(m[1]),int(m[2])))
 return [{'season':s,'episode':e} for s,e in sorted(out)]
def enrich(row):
 files=row['files']
 useful=[f for f in files if not re.search(r'(?i)(?:^|[/\\ ._-])(?:sample|trailer)(?:[/\\ ._-]|$)',f['path'])]
 for f in files:
  f['preview']=f not in useful;f['codes']=codes(f['path'])
  if not f['codes'] and len(useful)==1 and not f['preview']:f['codes']=codes(row['title'])
 return row
CSFD="""INSERT INTO titles(id,url,title,rating,kind,year,parent_id,series_id,season,episode,aliases,genres,poster,description,runtime,cast_members,directors,background,thumbnail,released) SELECT (payload->>'id')::bigint,payload->>'url',payload->>'title',(payload->>'rating')::smallint,payload->>'kind',(payload->>'year')::integer,(payload->>'parent_id')::bigint,(payload->>'series_id')::bigint,(payload->>'season')::integer,(payload->>'episode')::integer,ARRAY(SELECT jsonb_array_elements_text(coalesce(payload->'aliases','[]'))),ARRAY(SELECT jsonb_array_elements_text(coalesce(payload->'genres','[]'))),payload->>'poster',payload->>'description',payload->>'runtime',coalesce(payload->'cast','[]'),coalesce(payload->'directors','[]'),payload->>'background',payload->>'thumbnail',(payload->>'released')::date FROM stage ON CONFLICT(id) DO UPDATE SET url=excluded.url,title=excluded.title,rating=excluded.rating,kind=excluded.kind,year=excluded.year,parent_id=excluded.parent_id,series_id=excluded.series_id,season=excluded.season,episode=excluded.episode,aliases=excluded.aliases,genres=excluded.genres,poster=excluded.poster,description=excluded.description,runtime=excluded.runtime,cast_members=excluded.cast_members,directors=excluded.directors,background=excluded.background,thumbnail=excluded.thumbnail,released=excluded.released;"""
SKT="""INSERT INTO torrents(id,url,title,added,category,csfd_ids,other_csfd_ids,observed_at,files,seeds,leeches) SELECT payload->>'id',payload->>'url',payload->>'title',(payload->>'added')::date,(payload->>'category')::integer,ARRAY(SELECT value::bigint FROM jsonb_array_elements_text(payload->'csfd_ids')),ARRAY(SELECT value::bigint FROM jsonb_array_elements_text(payload->'other_csfd_ids')),(payload->>'observed_at')::timestamptz,payload->'files',(payload->>'seeds')::integer,(payload->>'leeches')::integer FROM stage ON CONFLICT(id) DO UPDATE SET title=excluded.title,added=excluded.added,category=excluded.category,csfd_ids=excluded.csfd_ids,other_csfd_ids=excluded.other_csfd_ids,observed_at=excluded.observed_at,files=excluded.files,seeds=excluded.seeds,leeches=excluded.leeches;"""
def command(args):
 return (['docker','exec','-i',args.container] if args.container else [])+['psql','-X','-v','ON_ERROR_STOP=1','-U','videoteka','-d',args.database]

def run(args):
 from episode_match import SeriesIndex
 index=SeriesIndex()
 manifests=sorted(Path(args.releases).rglob('*.manifest.json'));assets=[]
 for manifest in manifests:
  m=json.loads(manifest.read_text());p=manifest.with_name(manifest.name.replace('.manifest.json','.jsonl.gz'))
  if m['schema']!=1 or m['source'] not in ['csfd','skt']:raise ValueError('Unsupported schema')
  with p.open('rb') as f:actual=hashlib.file_digest(f,'sha256').hexdigest()
  if actual!=m['sha256'] or p.stat().st_size!=m['bytes']:raise ValueError(f'Asset checksum mismatch: {p.name}')
  assets.append((p,m))
 if {m['source'] for p,m in assets}!={'csfd','skt'}:raise ValueError('Both releases required')
 def numbered_rows():
  for path,meta in assets:
   if meta['source']=='skt':
    with gzip.open(path,'rt',encoding='utf-8') as stream:
     for line in stream:
      row=json.loads(line)
      ids=row.get('csfd_ids',[])
      if len(ids)==1 and (ids[0] in index.parents or ids[0] in index.series):
       yield enrich(row)
 log=Path(args.log)
 with log.open('wb') as output:
  proc=subprocess.Popen(command(args),stdin=subprocess.PIPE,stdout=output,stderr=subprocess.STDOUT)
  def send(s):proc.stdin.write(s.encode('utf-8'))
  try:
   send(Path(__file__).with_name('schema.sql').read_text(encoding='utf-8-sig'))
   send('\nBEGIN;\nTRUNCATE links,library,files,torrents,titles,releases RESTART IDENTITY;\nCREATE TEMP TABLE stage(payload jsonb);\n')
   for p,m in sorted(assets,key=lambda item:item[1]['source']):
    if m['source']=='skt' and index.pending:
     index.finish()
     index.plan_ranges(numbered_rows())
    send('TRUNCATE stage;\nCOPY stage FROM STDIN;\n');n=0
    with gzip.open(p,'rt',encoding='utf-8') as f:
     for line in f:
      row=json.loads(line)
      if m['source']=='csfd':index.add(row)
      else:index.match(enrich(row))
      send(json.dumps(row,ensure_ascii=False,separators=(',',':')).replace('\\','\\\\')+'\n');n+=1
    send('\\.\n')
    if n!=m['exported']:raise ValueError(f'Count mismatch: {p.name}')
    send((CSFD if m['source']=='csfd' else SKT)+'\n')
    vals=[m['source'],p.parent.name,p.name,m['sha256']]
    send('INSERT INTO releases VALUES ('+','.join("'"+s.replace("'","''")+"'" for s in vals)+','+str(n)+');\n')
    print(p.name,n,flush=True)
   send('COMMIT;\n');proc.stdin.close();code=proc.wait()
   if code:raise RuntimeError('Import failed; see '+str(log))
  except BaseException:
   proc.kill();proc.wait();raise
 with log.open('ab') as output:
  subprocess.run(command(args),input=('BEGIN;\n'+''.join(Path(__file__).with_name(name).read_text(encoding='utf-8-sig') for name in ['file-index.sql','automatic-links.sql','library.sql'])+'\nANALYZE; COMMIT;').encode('utf-8'),stdout=output,stderr=subprocess.STDOUT,check=True)
 print('Imported and linked',dict(index.methods),flush=True)
 return index
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--releases',required=True);p.add_argument('--container',default='videoteka-mvp-db');p.add_argument('--log',required=True);p.add_argument('--database',default='videoteka');run(p.parse_args())
