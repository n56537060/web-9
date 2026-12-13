import sys,unittest,tempfile,json,os,io,importlib.util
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
 @unittest.skipUnless(importlib.util.find_spec("PIL"), "Pillow is installed in Stremio image jobs")
 def test_cache_avoids_fetch_and_failure_keeps_original_fallback(self):
  from PIL import Image
  font=Path(os.environ.get('POSTER_TEST_FONT','/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'))
  if not font.exists():self.skipTest('Set POSTER_TEST_FONT to a local DejaVu Sans Bold')
  raw=io.BytesIO();Image.new('RGB',(420,630),'green').save(raw,'JPEG')
  rows=[{'title_id':1,'poster':'https://image.pmgstatic.com/a.jpg','rating':68}]
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp)
   with patch.dict(os.environ,{'GITHUB_OUTPUT':''}):plan({'titles':rows},root)
   manifest=root/'batches/0000.json'
   with patch('poster_batches.download',return_value=raw.getvalue()) as fetch:
    run_batch(manifest,root/'cache',root/'out',font);self.assertEqual(fetch.call_count,1)
   with patch('poster_batches.download',side_effect=AssertionError('Must use cache')):
    run_batch(manifest,root/'cache',root/'out2',font)
   self.assertTrue(read(root/'out2/posters-0000.json')['items'][0]['cached'])
   with patch('poster_batches.download',side_effect=ValueError('Unavailable')):
    run_batch(manifest,root/'empty-cache',root/'fallback',font)
   item=read(root/'fallback/posters-0000.json')['items'][0]
   self.assertEqual(item['status'],'fallback');self.assertEqual(item['url'],rows[0]['poster'])
