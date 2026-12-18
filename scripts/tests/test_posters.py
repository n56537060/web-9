import sys,unittest,tempfile,json,os
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'stremio'))
from poster_batches import plan,read,run_batch

class PosterTests(unittest.TestCase):
 def test_batches_are_bounded_and_identical_posters_deduplicated(self):
  rows=[{'title_id':i,'poster':f'https://image.pmgstatic.com/{i}.jpg','rating':80} for i in range(1001)]
  rows.append({**rows[0],'title_id':2000})
  with tempfile.TemporaryDirectory() as tmp:
   with patch.dict(os.environ,{},clear=True):batches=plan({'titles':rows},tmp)
   self.assertEqual(len(batches),3)
   parts=[read(Path(tmp)/'batches'/f"{b['batch']}.json") for b in batches]
   self.assertEqual([len(p['items']) for p in parts],[500,500,1])
   self.assertEqual(parts[0]['items'][0]['title_ids'],[0,2000])
 def test_cache_avoids_fetch_and_failure_keeps_original_fallback(self):
  raw=b'\xff\xd8\xfftest\xff\xd9'
  rows=[dict(title_id=1,url='https://www.csfd.cz/film/1/',poster='https://image.pmgstatic.com/a.jpg',rating=68,year=1994,sources=[dict(source_title='Test (CZ/EN)')])]
  with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{'GITHUB_OUTPUT':''}):
   root=Path(tmp)
   plan({'titles':rows},root)
   manifest=root/'batches/0000.json'
   with patch('poster_batches.download',return_value=raw) as fetch:
    run_batch(manifest,root/'cache',root/'out')
    self.assertTrue(fetch.call_args.args[0].startswith('https://raw.githubusercontent.com/n56537060/web-'))
   rows[0]['year']=1995
   rows[0]['sources'][0]['source_title']='Test (SK/EN)'
   plan({'titles':rows},root)
   with patch('poster_batches.download',side_effect=AssertionError('Must use cache')):
    run_batch(manifest,root/'cache',root/'out2')
   item=read(root/'out2/posters-0000.json')['items'][0]
   self.assertTrue(item['cached'])
   self.assertNotEqual(item['key'],read(root/'out/posters-0000.json')['items'][0]['key'])
   svg=(root/'out2'/item['file']).read_text()
   for value in ('>1995<','>SK<','data:image/jpeg;base64,','68<tspan'):
    self.assertIn(value,svg)
   with patch('poster_batches.download',side_effect=ValueError('Unavailable')):
    run_batch(manifest,root/'empty-cache',root/'fallback')
   item=read(root/'fallback/posters-0000.json')['items'][0]
   self.assertEqual(item['status'],'fallback');self.assertEqual(item['url'],rows[0]['poster'])

 def test_priority_and_subtitles(self):
  from poster_svg import preferred_audio
  def audio(*titles):return preferred_audio([dict(source_title=t) for t in titles])
  self.assertEqual(audio('(DE/EN)','[SK]','(CZ)'), 'CZ')
  self.assertEqual(audio('(EN/SK)','(CZ titulky)'), 'SK')
  self.assertEqual(audio('(FR/ENG)','(CZ) subs'), 'EN')
  self.assertEqual(audio('(FR/DE)'), 'FR')
  self.assertIsNone(audio('CZ titulky','(HD)','sub: [CZ]'))

 def test_fill_from_saved_html_and_repair(self):
  from poster_store import collect, digest
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);(root/'pages').mkdir()
   page=root/'pages/a.html'
   data='<!-- report-metadata: {"success":true,"status":200,"url":"https://www.csfd.cz/film/1/"} -->\n<h1>Test</h1><script type="application/ld+json">{"image":"//image.pmgstatic.com/a.jpg"}</script>'
   page.write_bytes(data.encode())
   with patch('poster_store.download',return_value=b'\xff\xd8\xfftest\xff\xd9') as fetch:
    self.assertEqual(collect(root)['downloaded'],1)
    self.assertEqual(collect(root)['stored'],1)
    fetch.assert_called_once_with('https://image.pmgstatic.com/a.jpg')
    (root/'posters'/digest('https://image.pmgstatic.com/a.jpg')).write_bytes(b'broken')
    self.assertEqual(collect(root)['downloaded'],1)
    self.assertEqual(page.read_bytes(),data.encode())
    page.write_bytes(data.replace('a.jpg','b.jpg').encode())
    self.assertEqual(collect(root)['downloaded'],1)
    page.write_bytes(data.replace('true','false').encode())
    self.assertEqual(collect(root)['downloaded'],0)
    self.assertEqual(fetch.call_count,3)
