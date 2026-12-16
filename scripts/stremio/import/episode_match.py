"""Resolve uncoded series files within a single linked CSFD series."""
import re
import unicodedata
from collections import Counter, defaultdict

from rapidfuzz.distance.Levenshtein import normalized_similarity


def normalize(value):
    ascii_text = unicodedata.normalize("NFKD", value.lower()).encode("ascii", "ignore")
    return " ".join(re.findall("[a-z0-9]+", ascii_text.decode()))


def seasons(text):
    span = re.search(r"(?i)\b(?:s|season *)?(\d{1,2})\.?\s*[-–—]\s*s?(\d{1,2})\.?\s*(?:série|serie|seria|řada|rada)\b", text)
    if span:
        return {int(span[1]), int(span[2])}
    return {int(a or b) for a, b in re.findall(
        r"\b(?:s|season |serie |seria |rada )0*(\d{1,2})\b|\b(\d{1,2}) (?:serie|seria|rada|sezona)\b",
        normalize(text))}


def parse(path, title):
    stem = re.split(r"[/\\]", path)[-1].rsplit(".", 1)[0]
    if re.search(r"\b(?:sample|extras?|bonus|ova|special|trailer|video ts|bdmv|thumb|disc|menu|making of|ukazka)\b", normalize(path)):
        return None
    if re.search(r"(?i)\d\s*[-+&]\s*e?\d{1,3}\b|\bs\d+e\d+", stem):
        return None
    text = normalize(stem)
    if title and text.startswith(title + " "):
        text = text[len(title):].strip()
    text = re.sub(r"\b(?:s|season )\d{1,2}\b", "", text).strip()
    marks = list(re.finditer(r"\b(?:e|ep|dil|epizoda|cast) *(\d{1,4})\b|\b(\d{1,4}) (?:dil|cast|epizoda)\b", text))
    if len(marks) > 1:
        return None
    # Keep explicit markers even when language tags precede them.
    number = prefix = None
    if marks:
        mark = marks[0]
        number = int(mark[1] or mark[2])
        text = text[:mark.start()] + " " + text[mark.end():]
    text = re.split(r"\b(?:1080[pi]?|720p?|2160p?|480p|4k|bluray|blu ray|[hx]26[45]|web dl|webrip|dvdrip|hdtv|hevc|hdr|ac3|cz|sk|dabing|10bit|aac)\b", text)[0].strip()
    if not marks:
        short = re.match(r"^([a-z]{2,6})(\d{2,3})\b", text)
        if short and short[1] not in {"dvd", "cd", "vol", "avc", "rip", "hdtv"}:
            prefix, number = short[1], int(short[2])
            text = text[short.end():]
        else:
            nums = list(re.finditer(r"\b\d{1,3}\b", text))
            if len(nums) == 1 and (nums[0].start() == 0 or nums[0].end() == len(text)):
                match = nums[0]
                number = int(match[0])
                text = text[:match.start()] + " " + text[match.end():]
        if number in {264, 265, 480, 576, 720}:
            return None
    return number, " ".join(text.split()), prefix


def meaningful(name):
    return len(name) >= 6 and not re.fullmatch(r"(?:episode|epizoda|dil|cast|part|ep) ?\d*|\d+", name)


def resolve(files, title, source, linked_season, episodes):
    occupied = {(c["season"], c["episode"]) for f in files for c in f["codes"]}
    series_seasons = {s for s, _ in episodes}
    if all(f["codes"] or f["preview"] for f in files):
        return
    title = normalize(title)
    names = {key: normalize(name) for key, name in episodes.items() if name}
    source_seasons = seasons(source)
    # A range describes the whole pack, not the season of any one file.
    proposals = defaultdict(list)
    prefixes = defaultdict(set)
    for file in files:
        if file["preview"] or file["codes"]:
            continue
        parsed = parse(file["path"], title)
        if not parsed:
            continue
        number, name, prefix = parsed
        hints = seasons(file["path"])
        if not hints and len(source_seasons) == 1:
            hints = source_seasons.copy()
        if linked_season is not None:
            hints.add(linked_season)
        if len(hints) > 1 or 0 in hints or number == 0:
            continue
        season = next(iter(hints), None)
        if season is None and len(series_seasons) == 1:
            season = next(iter(series_seasons))
        if not episodes and not season and len(source_seasons) <= 1:
            season = 1

        # A distinctive title can disambiguate seasons. A conflicting title
        # vetoes a numeric guess even if its episode is already occupied.
        best = runner_up = 0
        winner = None
        if meaningful(name) and len(names) * len(files) <= 300000:
            for key, label in names.items():
                if (season and season != key[0]) or not meaningful(label):
                    continue
                score = normalized_similarity(name, label, score_cutoff=0.75)
                if score > best:
                    best, runner_up, winner = score, best, key
                else:
                    runner_up = max(runner_up, score)
        if best >= 0.85 and number and winner[1] != number:
            continue
        if best >= 0.87 and best - runner_up >= 0.12:
            key = winner
        elif number and season:
            key = season, number
        else:
            continue
        if key in occupied or (episodes and key not in names):
            continue
        if prefix:
            prefixes[prefix].add(key)
        proposals[key].append((file, prefix))

    for (season, number), candidates in proposals.items():
        if len(candidates) != 1:
            continue
        file, prefix = candidates[0]
        if prefix and len(prefixes[prefix]) < 3:
            continue
        file["codes"] = [{"season": season, "episode": number}]


class SeriesIndex:
    """Collect only series metadata while streaming the CSFD assets first."""

    def __init__(self):
        self.series = {}
        self.parents = {}
        self.pending = []
        self.episodes = defaultdict(dict)

    def add(self, row):
        kind = row.get("kind") or ""
        if "seri" in kind.lower():
            self.series[row["id"]] = row["title"]
        if kind == "série":
            self.parents[row["id"]] = (row.get("series_id") or row.get("parent_id"), row.get("season"))
        if row.get("episode"):
            self.pending.append((row.get("series_id"), row.get("parent_id"), row.get("season"),
                                 row["episode"], row["title"]))

    def finish(self):
        for root, parent, season, number, title in self.pending:
            parent_root, parent_season = self.parents.get(parent, (parent, None))
            table = self.episodes[root or parent_root]
            key = (season or parent_season or 1, number)
            table[key] = None if key in table else title
        self.pending.clear()

    def match(self, row):
        ids = row.get("csfd_ids", [])
        if len(ids) != 1:
            return
        root, season = self.parents.get(ids[0], (ids[0], None))
        if root in self.series:
            resolve(row["files"], self.series[root], row["title"], season, self.episodes.get(root, {}))
