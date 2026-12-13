"""Media and premiere dates from stored CSFD overview HTML, without HTTP."""
import html,re
from datetime import datetime
from urllib.parse import urlsplit

def attributes(tag):
 return {m[1].lower():html.unescape(m[2] if m[2] is not None else m[3]) for m in re.finditer(r'''([\w-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')''',tag)}

def photo_url(value):
 value=html.unescape(value)
 if value.startswith('//'):value='https:'+value
 u=urlsplit(value)
 return value if u.scheme=='https' and u.hostname=='image.pmgstatic.com' and '/files/images/film/photos/' in u.path else None

def media_details(s):
 result={}
 sections=re.findall(r'<section\b[^>]*>.*?</section>',s,re.S|re.I)
 gallery='\n'.join(x for x in sections if 'gallery-item' in x and re.search(r'<h[23]\b[^>]*>\s*Galerie\b',x))
 if not gallery:
  # Episode overview hero sometimes is the only photograph on the page.
  hero=re.search(r'<div\b[^>]*class="main-movie".*?(?=<div\b[^>]*class="film-info-content")',s,re.S)
  gallery=hero[0] if hero else ''
 candidates=[]
 for order,tag in enumerate(re.findall(r'<img\b[^>]*>',gallery,re.I)):
  a=attributes(tag);url=photo_url(a.get('src',''))
  try:w,h=int(a.get('width',0)),int(a.get('height',0))
  except ValueError:continue
  if not url or h<=0 or not 1.2<=w/h<=2.5:continue
  tail=url.split('/files/',1)[1]
  variants={url}
  for v in re.findall(r'(?:https:)?//image\.pmgstatic\.com/[^\s"<> ,]+',gallery):
   v=photo_url(v)
   if v and v.split('/files/',1)[1]==tail:variants.add(v)
  sized=[]
  for v in variants:
   m=re.search(r'/resized/w(\d+)/',v)
   if m:sized.append((int(m[1]),v))
  bounded=[v for v in sized if v[0]<=2000]
  background=max(bounded or sized,default=(w,url))[1]
  small=[v for v in sized if v[0]<=400]
  thumbnail=max(small,default=min(sized,default=(w,url)))[1]
  candidates.append((abs(w/h-16/9),order,background,thumbnail))
 if candidates:
  _,_,result['background'],result['thumbnail']=min(candidates)
 else:
  # OpenGraph is a fallback only for actual scene photographs, never posters.
  for tag in re.findall(r'<meta\b[^>]*>',s,re.I):
   a=attributes(tag);url=photo_url(a.get('content',''))
   if a.get('property')=='og:image' and url:
    result.update(background=url,thumbnail=url);break
 dates=[]
 for section in sections:
  if not re.search(r'<section\b[^>]*class=["\'][^"\']*\bbox-premieres\b',section):continue
  for value in re.findall(r'(?<!\d)\d{1,2}\.\s*\d{1,2}\.\s*\d{4}(?!\d)',section):
   try:dates.append(datetime.strptime(re.sub(r'\s','',value),'%d.%m.%Y').date())
   except ValueError:pass
 if dates:result['released']=min(dates).isoformat()
 return result
