"""Resolve episode files within the linked CSFD series or season."""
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


def align_season(files, season, episodes):
    """Match local numbering only against episodes of the referenced season."""
    labels = defaultdict(set)
    for key, title in episodes.items():
        label = normalize(title or "")
        if meaningful(label):
            labels[label].add(key)
    blocked = set()
    for i, file in enumerate(files):
        if file["preview"]:
            continue
        codes = file["codes"]
        if len(codes) <= 1:
            stem = re.split(r"[/\\]", file["path"])[-1].rsplit(".", 1)[0]
            text = normalize(stem)
            # Match whole trailing titles after release prefixes, longest first.
            words = text.split()
            for start in range(len(words)):
                label = " ".join(words[start:])
                if label not in labels:
                    continue
                if len(labels[label]) == 1:
                    (s, number), = labels[label]
                    file["codes"] = [{"season": s, "episode": number}]
                else:
                    blocked.add(i)
                break
        if any(code["season"] != season for code in file["codes"]):
            blocked.add(i)
        if i in blocked:
            file["codes"] = []
    # Don't pass rejected explicit codes to the uncoded-file fallback.
    return [f for i, f in enumerate(files) if i not in blocked]


class SeriesIndex:
    """Collect only series metadata while streaming the CSFD assets first."""

    def __init__(self):
        self.series = {}
        self.parents = {}
        self.pending = []
        self.children = defaultdict(dict)
        self.season_names = {}
        self.offsets = {}
        self.methods = Counter()
        self.episodes = defaultdict(dict)

    def add(self, row):
        kind = row.get("kind") or ""
        if "seri" in kind.lower():
            self.series[row["id"]] = row["title"]
        if kind == "série":
            self.season_names[row["id"]] = [row["title"].split(" - ")[-1], *(row.get("aliases") or [])]
            self.parents[row["id"]] = (row.get("series_id") or row.get("parent_id"), row.get("season"))
        if row.get("episode"):
            self.pending.append((row.get("series_id"), row.get("parent_id"), row.get("season"),
                                 row["episode"], row["title"]))

    def finish(self):
        numbers = defaultdict(set)
        for root, parent, season, _, _ in self.pending:
            if parent in self.parents and season is not None and root in (None, self.parents[parent][0]):
                numbers[parent].add(season)
        for parent, seasons_found in numbers.items():
            root, declared = self.parents[parent]
            if declared is None and len(seasons_found) == 1:
                self.parents[parent] = root, next(iter(seasons_found))

        for root, parent, season, number, title in self.pending:
            parent_root, parent_season = self.parents.get(parent, (parent, None))
            table = self.episodes[root or parent_root]
            key = (season or parent_season or 1, number)
            table[key] = None if key in table else title
            if parent in self.parents and root in (None, parent_root) and key[0] == parent_season:
                children = self.children[parent]
                children[key] = None if key in children else title
        self.pending.clear()

    def plan_ranges(self, rows):
        """Use maxima, not file counts: releases can overlap or omit episodes."""
        ranges = defaultdict(lambda: defaultdict(set))
        for row in rows:
            ids = row.get("csfd_ids", [])
            if len(ids) != 1:
                continue
            root, season = self.parents.get(ids[0], (ids[0], None))
            if root not in self.series or (ids[0] in self.parents and season is None):
                continue
            for local, files in numbered_groups(row["files"]).items():
                ranges[root, season][local].update(files.values())
        self.offsets.clear()
        for (root, season), groups in ranges.items():
            if season is None or len(groups) < 2:
                continue
            order = sorted(groups)
            if order[-1] - order[0] + 1 != len(order):
                continue
            if any(min(ns) != 1 or len(ns) < 3 for ns in groups.values()):
                continue
            target = {n for (sn, n), title in self.episodes[root].items() if sn == season and title}
            if not target or target != set(range(1, len(target) + 1)):
                continue
            offset = len(target) - sum(max(ns) for ns in groups.values())
            if offset:
                # A preceding pack may reference only the parent series.
                prev = ranges.get((root, None), {}).get(order[0]-1)
                if not prev or min(prev) != 1 or max(prev) != offset or len(prev) < .9 * offset:
                    continue
            for local in order:
                self.offsets[root, season, local] = offset
                offset += max(groups[local])

    def match(self, row):
        ids = row.get("csfd_ids", [])
        if len(ids) != 1:
            return
        root, season = self.parents.get(ids[0], (ids[0], None))
        files = row["files"]
        episodes = self.episodes.get(root, {})
        # With no CSFD episodes or season number, retain the original file-based numbering.
        if ids[0] in self.parents and (season is not None or episodes):
            if season is None:
                # A season link with no reliable numbering cannot imply season one.
                for file in files:
                    file["codes"] = []
                return
            episodes = self.children.get(ids[0], {})
            original = numbered_groups(files)
            files = align_season(files, season, episodes)
        if root in self.series:
            resolve(files, self.series[root], row["title"], season, episodes)
        if ids[0] in self.parents and season is not None:
            self.restore_groups(row, original, root, season, ids[0])

    def restore_groups(self, row, groups, root, season, ref):
        files = row["files"]
        known = defaultdict(set)
        labels = defaultdict(set)
        for key, title in self.episodes[root].items():
            if title:
                known[key[0]].add(key[1])
                label = normalize(title)
                if meaningful(label):
                    labels[label].add(key)
        occupied = {(c["season"], c["episode"]) for f in files for c in f["codes"]}
        hint = seasons(row["title"])
        if len(hint) == 2 and re.search(r"\d\.?\s*[-–—]\s*\d", row["title"]):
            hint = set(range(min(hint), max(hint)+1))
        title = " " + normalize(row["title"]) + " "
        linked = any(len(normalize(n)) >= 5 and " " + normalize(n) + " " in title
                     for n in self.season_names[ref])
        for local, group in groups.items():
            missing = [i for i in group if not files[i]["codes"]]
            numbers = set(group.values())
            if not missing or len(numbers) != len(group):
                continue
            hits = {}
            for i in group:
                name = re.split(r"[/\\]", files[i]["path"])[-1].rsplit(".", 1)[0]
                words = normalize(name).split()
                for start in range(len(words)):
                    matches = labels.get(" ".join(words[start:]))
                    if matches:
                        if len(matches) == 1:
                            hits[i] = next(iter(matches))
                        break
            votes = {(sn, n-group[i]) for i, (sn,n) in hits.items()}
            target, offset = season, 0
            if len(votes) == 1 and len(hits) >= max(3, .6 * len(group)):
                target, offset = next(iter(votes))
                method = "title-offset"
            elif linked and (not hint or season in hint) and len(groups) == 1 and numbers == known[season] and len(numbers) >= 3 and not votes:
                method = "season-title"
            elif (not linked or len(hint) > 1) and local in hint and len(numbers) >= 3 and numbers == known[local] and (len(hint) == 1 or set(groups) == hint):
                target = local
                method = "complete-pack"
            elif (root, season, local) in self.offsets:
                offset = self.offsets[root, season, local]
                method = "range"
            else:
                continue
            # A single contradictory anchor vetoes extrapolation for the group.
            if any((target, group[i]+offset) != key for i, key in hits.items()):
                continue
            if any((c["season"], c["episode"]) != (target, n+offset)
                   for i,n in group.items() for c in files[i]["codes"]):
                continue
            for i in missing:
                number = group[i] + offset
                if number not in known[target] or (target,number) in occupied:
                    continue
                files[i]["codes"] = [{"season":target, "episode":number}]
                occupied.add((target,number))
                evidence = "title" if i in hits else method
                files[i]["match_method"] = evidence
                self.methods[evidence] += 1


def numbered_groups(files):
    groups = defaultdict(dict)
    for i, file in enumerate(files):
        if not file["preview"] and len(file["codes"]) == 1:
            code = file["codes"][0]
            if code["season"] and code["episode"]:
                groups[code["season"]][i] = code["episode"]
    return groups
