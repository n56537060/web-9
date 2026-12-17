"""Export linked catalogue and original file indices from the disposable build DB."""
import argparse,json,os,subprocess
from pathlib import Path
QUERY="""BEGIN READ ONLY;
WITH sources AS (
 SELECT l.title_id,json_agg(json_build_object(
 'season',l.season,'episode',l.episode,'episode_title',e.title,'episode_description',e.description,'episode_runtime',e.runtime,
 'episode_thumbnail',e.thumbnail,'episode_released',e.released,
 'match_method',t.files->(f.ordinal-1)->>'match_method','path',f.path,'size_label',f.size_label,'file_index',(t.files->(f.ordinal-1)->>'file_index')::integer,
 'torrent_id',t.id,'source_title',t.title,'seeds',t.seeds,'leeches',t.leeches
 ) ORDER BY l.season,l.episode,t.seeds DESC NULLS LAST,t.id,f.ordinal) AS sources
 FROM links l JOIN files f ON f.id=l.file_id JOIN torrents t ON t.id=f.torrent_id
 LEFT JOIN titles e ON e.id=l.episode_id
 GROUP BY l.title_id
)
SELECT row_to_json(r) FROM (
 SELECT lib.title_id,lib.title,lib.rating,lib.year,lib.kind,lib.poster,lib.genres,
 lib.available_at,t.url,t.aliases,t.description,t.runtime,t.background,t.thumbnail,t.released,t.cast_members AS cast,t.directors,s.sources FROM library lib JOIN titles t ON t.id=lib.title_id
 JOIN sources s ON s.title_id=lib.title_id ORDER BY lib.available_at DESC,lib.title_id
) r; ROLLBACK;
"""
def export(output,version,container=None,database='videoteka',enrich=None):
 command=(['docker','exec','-i',container] if container else [])+['psql','-X','-qAt','-v','ON_ERROR_STOP=1','-U','videoteka','-d',database]
 # SQL output is streamed one title per line; stderr remains visible and failures abort.
 with Path(output).open('w',encoding='utf-8') as out:
  proc=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
  proc.stdin.write(QUERY.encode());proc.stdin.close()
  out.write('{"schema":1,"catalogueVersion":'+json.dumps(version)+',"titles":[');count=0
  for raw in proc.stdout:
   row=json.loads(raw)
   if any(type(s.get('file_index')) is not int or s['file_index']<0 for s in row['sources']):
    proc.kill();proc.wait();raise ValueError('Missing original file_index; regenerate SKTorrent release')
   if enrich:enrich(row)
   if count:out.write(',')
   out.write(json.dumps(row,ensure_ascii=False,separators=(',',':')));count+=1
  if proc.wait():raise RuntimeError('Snapshot query failed')
  if not count:raise ValueError('Empty catalogue')
  out.write(']}')
 print(json.dumps({'titles':count,'version':version}),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--output',required=True);p.add_argument('--version',required=True);p.add_argument('--container');p.add_argument('--database',default='videoteka');a=p.parse_args();export(a.output,a.version,a.container,a.database)
