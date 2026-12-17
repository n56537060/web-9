"""Build from checksummed release assets. The database must be disposable."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from publish_catalog import build
sys.path.insert(0,str(Path(__file__).with_name('import')))
from import_releases import run
from export_snapshot import export

def prepare(work):
 work=Path(work);work.mkdir(parents=True,exist_ok=True)
 m=build(work/'catalogue');releases=work/'releases'
 for a in m['assets']:
  src=work/'catalogue'/a['name'];dst=releases/a['source']/src.name
  dst.parent.mkdir(parents=True,exist_ok=True);src.replace(dst)
  dst.with_name(dst.name.replace('.jsonl.gz','.manifest.json')).write_text(json.dumps(a),encoding='utf-8')
 index=run(argparse.Namespace(releases=str(releases),container=None,database='videoteka',log=str(work/'import.log')))
 from online import load_online,attach
 online=load_online(work/'catalogue',m)
 export(work/'snapshot.json',m['version'],enrich=lambda row:attach(row,online,index))
 (work/'torrent-index.json').write_text('{"schema":1,"torrents":{}}',encoding='utf-8')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--work',required=True);a=p.parse_args();prepare(a.work)
