"""Optional online attachments belong to the same SKT release as the torrent rows."""
import gzip
import hashlib
import json
import re
import zlib
from http.client import HTTPException
from collections import defaultdict

from episode_match import resolve, normalize
from import_releases import codes
from publish_catalog import get


def load_online(catalogue, manifest, fetch=get):
    release = manifest["releases"]["skt"]
    provenance = json.loads((catalogue / "provenance.json").read_text(encoding="utf-8"))
    by_title = defaultdict(dict)
    for part in provenance["skt"]:
        meta = part.get("online")
        if not meta:
            continue
        repo = part["repository"].split("/")[-1]
        try:
            if not re.fullmatch(r"skt-\d+", repo):
                raise ValueError("Invalid repository")
            url = f'https://github.com/{release["repository"]}/releases/download/{release["tag"]}/{repo}.online.gz'
            data = fetch(url)
            if hashlib.sha256(data).hexdigest() != meta["sha256"]:
                raise ValueError("Checksum mismatch")
            rows = [json.loads(line) for line in gzip.decompress(data).splitlines()]
            if len(rows) != meta["rows"]:
                raise ValueError("Record count mismatch")
            for row in rows:
                for v in row["videos"]:
                    vid = v["videoId"]
                    if type(vid) is not int or vid <= 0 or not isinstance(v["title"], str):
                        continue
                    for src in v["sources"]:
                        height = src["height"]
                        if type(height) is int and re.fullmatch(
                            rf"https://online[0-9]*\.sktorrent\.eu/media/videos/+h264/{vid}_{height}p\.mp4", src["url"]
                        ):
                            by_title[row["csfdId"]][vid, height] = (v["title"], src["url"])
        except (OSError, EOFError, ValueError, KeyError, TypeError, HTTPException, zlib.error) as error:
            print(f"::warning::Ignoring online data for {repo}: {error}")
    return by_title


def attach(row, online, index):
    root = row["title_id"]
    groups = {(s["season"], s["episode"]) for s in row["sources"]}
    series = any(e for _, e in groups)
    episodes = index.episodes.get(root, {})
    for (vid, height), (title, url) in online.get(root, {}).items():
        if re.search(r"\b(trailer|teaser|ukazka|bonus|sample)\b", normalize(title)):
            continue
        matches = codes(title)
        if series:
            item = dict(path=title.replace("/", " ") + ".mp4", codes=matches, preview=False)
            resolve([item], row["title"], title, None, episodes)
            if len(item["codes"]) != 1:
                continue
            code = item["codes"][0]
            key = code["season"], code["episode"]
            if key not in groups:
                continue
        else:
            if matches or len(groups) != 1:
                continue
            key = next(iter(groups))
        row["sources"].append(dict(season=key[0], episode=key[1], online=url,
                                   height=height, source_title=title, video_id=vid))
