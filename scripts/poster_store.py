"""Store the original poster once per image URL in its HTML partition."""
import hashlib
import json
from pathlib import Path
import sys
import urllib.request
from urllib.parse import urlsplit


def image_type(data):
    if data.startswith(b'\xff\xd8\xff') and data.rstrip().endswith(b'\xff\xd9'):
        return 'jpeg'
    if data.startswith(b'\x89PNG\r\n\x1a\n') and b'IEND' in data[-12:]:
        return 'png'
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP' and len(data) == 8 + int.from_bytes(data[4:8], 'little'):
        return 'webp'
    raise ValueError('Unsupported or incomplete image')


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def allowed(url):
    return bool(url) and urlsplit(url).netloc == 'image.pmgstatic.com' and urlsplit(url).scheme == 'https'


def download(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'Videoteka poster export/1.0'})
    with urllib.request.urlopen(req, timeout=20) as response:
        data = response.read(10 * 1024**2 + 1)
        if len(data) > 10 * 1024**2:
            raise ValueError('Image exceeds 10 MiB')
        image_type(data)
        return data


def collect(directory):
    from export_catalog import metadata, csfd
    posters = directory / 'posters'
    posters.mkdir(exist_ok=True)
    stats = dict(stored=0, downloaded=0, failed=0, invalid=0)
    seen = set()
    for path in sorted((directory / 'pages').glob('*.html')):
        try:
            meta, body, status = metadata(path.read_bytes())
            if status != 'exported':
                continue
            row = csfd(meta, body)
            url = row and row.get('poster')
            if not allowed(url) or url in seen:
                continue
        except (ValueError, KeyError, TypeError):
            stats['invalid'] += 1
            continue
        seen.add(url)
        target = posters / digest(url)
        if target.is_file():
            try:
                image_type(target.read_bytes())
                stats['stored'] += 1
                continue
            except ValueError:
                pass
        try:
            data = download(url)
            tmp = target.with_suffix('.tmp')
            tmp.write_bytes(data)
            tmp.replace(target)
            stats['downloaded'] += 1
        except Exception as exc:
            stats['failed'] += 1
            print(f'Poster {target.name[:12]}: {type(exc).__name__}', flush=True)
            if getattr(exc, 'code', None) in (403, 429):
                print('Stopping poster requests for this partition')
                break
    print(json.dumps(stats))
    return stats


if __name__ == '__main__':
    collect(Path(sys.argv[1]))
