"""Deterministic rating overlay for export-time poster generation (Pillow)."""
from PIL import Image, ImageDraw, ImageFont, ImageOps

COLORS = {'red': '#c82038', 'blue': '#2864b9', 'grey': '#64686f'}

def render_poster(source, rating, font_path, variant='B', width=420, top_fraction=None):
    poster = ImageOps.fit(ImageOps.exif_transpose(source).convert('RGB'), (width, width * 3 // 2), method=Image.Resampling.LANCZOS)
    if rating is None:
        return poster
    if not isinstance(rating, int) or not 0 <= rating <= 100:
        raise ValueError('Rating must be an integer from 0 to 100')
    color = COLORS['red' if rating >= 70 else 'blue' if rating >= 30 else 'grey']
    overlay = Image.new('RGBA', poster.size)
    draw = ImageDraw.Draw(overlay)
    font = ImageFont.truetype(str(font_path), round(width * .079))
    label = f'{rating} %'
    box = draw.textbbox((0, 0), label, font=font)
    tw, th = box[2]-box[0], box[3]-box[1]
    pad, margin = round(width*.027), round(width*.035)
    bw, bh = tw+pad*2, th+pad*2
    x, y = width-margin-bw, margin if top_fraction is None else round(poster.height*top_fraction)
    if variant in ('A','B'):
        draw.rounded_rectangle((x-1,y-1,x+bw+1,y+bh+1),radius=10,fill=(0,0,0,100))
        draw.rounded_rectangle((x,y,x+bw,y+bh),radius=9,fill=color if variant=='B' else (18,20,24,235))
        if variant=='A':
            draw.rounded_rectangle((x+4,y+7,x+8,y+bh-7),radius=2,fill=color)
        draw.text((x+pad-box[0],y+pad-box[1]), label, font=font,fill='white')
    elif variant=='C':
        y = poster.height-bh-margin
        draw.rectangle((0,y-margin//2,width,poster.height),fill=(12,14,18,225))
        draw.ellipse((x-17,y+bh//2-5,x-7,y+bh//2+5),fill=color)
        draw.text((x+pad-box[0],y+pad-box[1]),label,font=font,fill='white')
    else:
        raise ValueError('Unknown badge variant')
    return Image.alpha_composite(poster.convert('RGBA'),overlay).convert('RGB')
