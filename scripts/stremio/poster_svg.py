"""Static variant A. Embed only raster bytes, never remote markup or free text."""
import base64
import re

LANGS = 'CZ SK EN DE FR IT ES PL HU RU UA UK JP JA KO ZH PT NL SV FI DA NO TR RO BG HR SL EL HI AR HE TH VI'.split()
ALIASES = dict(CZE='CZ', CES='CZ', SLK='SK', SLO='SK', ENG='EN', GER='DE', DEU='DE', FRA='FR',
               ITA='IT', SPA='ES', POL='PL', RUS='RU', JPN='JP', HUN='HU', UKR='UA')
GROUP = re.compile(r'[\[(]([A-Z]{2,3}(?:[/, +]+[A-Z]{2,3})*)[\])](?!\s*(?:tit|sub))', re.I)


def preferred_audio(sources):
    found = []
    for source in sources:
        name = source.get('source_title') or ''
        for group in GROUP.finditer(name):
            if re.search(r'(?:tit(?:ulky)?|sub(?:titles|s)?)\s*[:=-]?\s*$', name[:group.start()], re.I):
                continue
            for tag in re.split(r'[/, +]+', group[1].upper()):
                code = ALIASES.get(tag, tag)
                if code in LANGS and code not in found:
                    found.append(code)
    return next((code for code in ('CZ','SK','EN') if code in found), found[0] if found else None)


def render_svg(raw, mime, rating, year, audio):
    if mime not in ('jpeg','png','webp') or type(rating) is not int or not 0 <= rating <= 100:
        raise ValueError('Invalid poster')
    color = '#cb1835' if rating >= 70 else '#1761b9' if rating >= 30 else '#4a505c'
    year = str(year) if re.fullmatch('[0-9]{4}', str(year)) else ''
    sound = ''
    if audio in LANGS:
        sound = f'''<g transform="translate(302 580)">
<path d="M0 10v6 M8 4v17 M16 0v26 M24 8v10" stroke="white" stroke-width="5" stroke-linecap="round"/>
<text x="37" y="24" font-size="30">{audio}</text></g>'''
    footer = f'''<rect width="420" height="149" fill="url(#shade)" transform="translate(420 630) rotate(180)"/>
<text x="24" y="605">{year}</text>{sound}''' if sound or year else ''
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="420" height="630" viewBox="0 0 420 630">
<image width="420" height="630" preserveAspectRatio="xMidYMid slice" href="data:image/{mime};base64,{base64.b64encode(raw).decode('ascii')}"/>
<defs><linearGradient id="shade" x2="0" y2="1"><stop stop-color="#060811" stop-opacity=".96"/><stop offset="1" stop-color="#060811" stop-opacity="0"/></linearGradient></defs>
<g fill="white" font-family="Segoe UI,Arial" font-size="32" font-weight="700">
{footer}
<rect x="302" y="18" width="100" height="52" rx="26" fill="{color}" stroke="#ffffff55" stroke-width="2"/>
<text x="352" y="56" text-anchor="middle" font-size="34">{rating}<tspan font-size="25" dx="3">%</tspan></text>
</g></svg>'''.encode('ascii')
