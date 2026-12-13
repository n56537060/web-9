import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from csfd_media import media_details

class MediaTests(unittest.TestCase):
 def test_scene_sizes_and_earliest_valid_premiere(self):
  stem='//image.pmgstatic.com/cache/resized/'
  photo='/files/images/film/photos/1/photo.jpg'
  s='<section><h2>Galerie <span>(2)</span></h2><div class="gallery-item"><source srcset="'+stem+'w360'+photo+' 1x, '+stem+'w1989'+photo+' 3x"><img src="'+stem+'w663'+photo+'" width="663" height="372"></div></section>'
  s+='<section class="updated-box box-premieres"><span title="12.04.2024 Apple">12.04.2024</span><span>15.04.2024</span><span>31.02.2024</span></section><time>01.01.1990</time>'
  d=media_details(s)
  self.assertEqual(d['released'],'2024-04-12')
  self.assertIn('/w1989/',d['background']);self.assertIn('/w360/',d['thumbnail'])
 def test_no_date_from_year_reviews_or_other_sections(self):
  self.assertEqual(media_details('<script>{"dateCreated":"1999"}</script><time>12.01.2000</time>'),{})
 def test_poster_and_unrelated_image_are_not_backdrops(self):
  self.assertEqual(media_details('<meta property="og:image" content="https://image.pmgstatic.com/files/images/film/posters/1.jpg"><img src="https://other.invalid/image.jpg">'),{})
 def test_og_scene_fallback(self):
  u='https://image.pmgstatic.com/cache/resized/w936/files/images/film/photos/1.jpg'
  self.assertEqual(media_details('<meta property="og:image" content="'+u+'">'),{'background':u,'thumbnail':u})
