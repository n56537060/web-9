"""Resolve episode files within the linked CSFD series or season."""
import re
import unicodedata
from collections import Counter, defaultdict

from rapidfuzz.distance.Levenshtein import normalized_similarity


def normalize(value):
    ascii_text = unicodedata.normalize("NFKD", value.lower()).encode("ascii", "ignore")
    return " ".join(re.findall("[a-z0-9]+", ascii_text.decode()))


def is_parody_release(source, title):
    """An explicitly labelled parody of the linked series is not an episode source."""
    if not title or "parodie" not in source.casefold():
        return False
    name = normalize(title)
    return bool(name) and (normalize(source) + " ").startswith(name + " parodie ")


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
        self.aliases = defaultdict(dict)
        self.known_ranges = defaultdict(set)
        self.alias_neighbors = defaultdict(lambda: defaultdict(set))
        self.children = defaultdict(dict)
        self.season_names = {}
        self.plans = {}
        self.offsets = {}
        self.methods = Counter()
        self.confirmed = defaultdict(set)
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
                                 row["episode"], row["title"], row.get("aliases") or ()))

    def finish(self):
        numbers = defaultdict(set)
        for root, parent, season, _, _, _ in self.pending:
            if parent in self.parents and season is not None and root in (None, self.parents[parent][0]):
                numbers[parent].add(season)
        for parent, seasons_found in numbers.items():
            root, declared = self.parents[parent]
            if declared is None and len(seasons_found) == 1:
                self.parents[parent] = root, next(iter(seasons_found))

        for root, parent, season, number, title, aliases in self.pending:
            parent_root, parent_season = self.parents.get(parent, (parent, None))
            table = self.episodes[root or parent_root]
            key = (season or parent_season or 1, number)
            if aliases:
                self.aliases[root or parent_root][key] = aliases
            table[key] = None if key in table else title
            if parent in self.parents and root in (None, parent_root) and key[0] == parent_season:
                children = self.children[parent]
                children[key] = None if key in children else title
        self.pending.clear()

    def plan_ranges(self, rows):
        """Use maxima, not file counts: releases can overlap or omit episodes."""
        ranges = defaultdict(lambda: defaultdict(set))
        names = defaultdict(list)
        for ref, (root, sn) in self.parents.items():
            if sn:
                names[root].append((sn, self.season_names[ref]))
        self.plans.clear()
        self.known_ranges.clear()
        self.alias_neighbors.clear()
        self.confirmed.clear()
        for row in rows:
            ids = row.get("csfd_ids", [])
            if len(ids) != 1:
                continue
            root, season = self.parents.get(ids[0], (ids[0], None))
            if root not in self.series or (ids[0] in self.parents and season is None):
                continue
            if is_parody_release(row["title"], self.series[root]):
                continue
            if any(self.parents.get(x,(x,None))[0] != root for x in row.get("other_csfd_ids", [])):
                continue
            if self.episodes.get(root):
                if root not in self.plans:
                    self.plans[root] = ReleasePlan(self.series[root], names[root], self.episodes[root])
                if season is not None:
                    self.plans[root].collect(row, season)
                    if root in self.aliases:
                        alias_alignment(row["files"], self.episodes[root], self.aliases[root],
                                        season, self.known_ranges[root])
            for local, files in numbered_groups(row["files"]).items():
                ranges[root, season][local].update(files.values())
            # Record title-confirmed boundaries before processing absolute numbers.
            # Do not transfer a numbering offset from one release to another.
            if ids[0] == root and self.episodes.get(root):
                resolve(row["files"], self.series[root], row["title"], None, self.episodes[root])
                self.plans[root].collect(row, season)
                if root in self.aliases and any(not f["codes"] for f in row["files"]):
                    alias_alignment(row["files"], self.episodes[root], self.aliases[root], None,
                                    self.known_ranges[root], collect=self.alias_neighbors[root])
                changes = root_changes(row["files"], self.episodes[root])
                self.confirmed[root].update(key for key, method in changes.values() if method == "title")
        self.offsets.clear()
        for (root, season), groups in ranges.items():
            if season is None or len(groups) < 2:
                continue
            order = sorted(groups)
            if order[-1] - order[0] + 1 != len(order):
                continue
            if any(min(ns) != 1 for ns in groups.values()):
                continue
            target = {n for (sn, n), title in self.episodes[root].items() if sn == season and title}
            if not target or target != set(range(1, len(target) + 1)):
                continue
            offset = len(target) - sum(max(ns) for ns in groups.values())
            if offset:
                # A preceding pack may reference only the parent series.
                prev = ranges.get((root, None), {}).get(order[0]-1)
                if not prev or min(prev) != 1 or max(prev) != offset:
                    continue
            for local in order:
                self.offsets[root, season, local] = offset
                offset += max(groups[local])

        by_root = defaultdict(dict)
        for (root, sn, local), offset in self.offsets.items():
            by_root[root][sn, local] = offset
        for root, plan in self.plans.items():
            plan.finish(by_root[root], self.confirmed[root])

    def match(self, row):
        ids = row.get("csfd_ids", [])
        if len(ids) != 1:
            return
        root, season = self.parents.get(ids[0], (ids[0], None))
        files = row["files"]
        if is_parody_release(row["title"], self.series.get(root)):
            for file in files:
                file["codes"] = []
            return
        uncoded = [f for f in files if not f["preview"] and not f["codes"]]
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

        elif ids[0] == root and root in self.series and episodes:
            changes = root_changes(files, episodes)
            changes.update(absolute_tail(files, episodes, self.confirmed.get(root)))
            for i, ((sn, number), method) in changes.items():
                files[i]["codes"] = [{"season": sn, "episode": number}]
                files[i]["match_method"] = method
                self.methods[method] += 1

        if uncoded and episodes and root in self.series:
            recover_by_title_and_number(uncoded, row, self.series[root], episodes)

        if ids[0] == root and root in self.series and episodes:
            if root in self.plans:
                self.methods.update(self.plans[root].apply(row, episodes))
            self.methods.update(fill_sequence(files, self.series[root], episodes))

        if root in self.aliases and episodes:
            matches = alias_alignment(row["files"], self.episodes[root], self.aliases[root],
                                      season, self.known_ranges[root], neighbors=self.alias_neighbors.get(root))
            self.methods.update(apply_aliases(matches, self.episodes[root], season))

        if episodes and root in self.series:
            self.methods.update(prefer_episode_titles(files, episodes, self.aliases.get(root, {})))

    def restore_groups(self, row, groups, root, season, ref):
        files = row["files"]
        known = defaultdict(set)
        for key, title in self.episodes[root].items():
            if title:
                known[key[0]].add(key[1])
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
            hits = title_hits(files, group, self.episodes[root])
            votes = {(sn, n-group[i]) for i, (sn,n) in hits.items()}
            target, offset = season, 0
            matched = {group[i] for i in hits}
            covers_target = False
            if len(votes) == 1 and len(matched) > 1:
                sn, _ = next(iter(votes))
                covers_target = {n for _, n in hits.values()} == known[sn]
            if len(votes) == 1 and (covers_target or {min(numbers), max(numbers)} <= matched):
                target, offset = next(iter(votes))
                method = "title-offset"
            elif linked and (not hint or season in hint) and len(groups) == 1 and numbers == known[season] and not votes:
                method = "season-title"
            elif (not linked or len(hint) > 1) and local in hint and numbers == known[local] and (len(hint) == 1 or set(groups) == hint):
                target = local
                method = "complete-pack"
            elif (any(n and n.casefold() in row["title"].casefold() and
                      " "+normalize(n)+" " in title for n in self.season_names[ref])
                  and not votes and len(groups) == 1 and len(missing) == len(group)
                  and not occupied and known[season] and numbers == known[season] | {len(known[season])+1}
                  and known[season] == set(range(1, len(known[season])+1))
                  and all(re.fullmatch(r"(?i).*?\bS\d+E\d+\.[a-z0-9]+", files[i]["path"]) for i in group)):
                # One trailing special beyond the linked season. Never renumber gaps.
                method = "season-title"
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



def numbered_title(path):
    """Extract the local numbering scheme, index and complete episode label."""
    stem = re.split(r"[/\\]", path)[-1].rsplit(".", 1)[0]
    match = re.search(r"(?i)(?:^| - )([a-z]+)(\d+) - (.+)", stem)
    if match:
        return match[1].lower(), int(match[2]), re.split(r"\s+\[", match[3])[0]
    match = re.search(r"(?i)(?:^|[. _-])s(\d+)e(\d+)[. _-]+(.+)", stem)
    if match:
        label = re.split(r"(?i)[. _-](?:480|720|1080|2160)p\b", match[3])[0]
        return "s"+str(int(match[1])), int(match[2]), label
    match = re.match(r"(?i)^\[\.?ep(\d+)\].*? - (.+)", stem)
    if match:
        return "ep", int(match[1]), match[2].rsplit(" - ", 1)[-1]
    return None


def alias_key(text):
    return normalize(text.replace("'", "").replace("’", ""))


def alias_alignment(files, episodes, aliases, linked, known_ranges, *, collect=None, neighbors=None):
    """Resolve a single ordered release. Only interpolate between compatible anchors."""
    numbers = {}
    scheme = None
    for f in files:
        if f["preview"]:
            continue
        parsed = numbered_title(f["path"])
        if not parsed or len(f["codes"]) > 1:
            return {}
        prefix, n, label = parsed
        if not n or n in numbers or scheme not in (None, prefix):
            return {}
        scheme = prefix
        numbers[n] = (f, alias_key(label))
    if not numbers:
        return {}
    labels = defaultdict(set)
    for key, primary in episodes.items():
        if not primary or (linked and key[0] != linked):
            continue
        for title in (primary, *aliases.get(key, ())):
            name = alias_key(title)
            if meaningful(name):
                labels[name].add(key)
    anchors = {}
    for n, (_, label) in sorted(numbers.items()):
        targets = labels.get(label)
        if targets:
            if len(targets) != 1:
                return {}
            anchors[n], = targets
    if len(anchors) < 2 or len({key[0] for key in anchors.values()}) != 1:
        return {}
    season = next(iter(anchors.values()))[0]
    resolved = anchors.copy()
    for a, b in zip(anchors, list(anchors)[1:]):
        left, right = anchors[a][1], anchors[b][1]
        if right <= left:
            return {}
        if right-left == b-a:
            for n in range(a+1, b):
                if n in numbers and episodes.get((season, left+n-a)):
                    resolved[n] = season, left+n-a
    # An absolute numbering prefix can continue across two release boundaries.
    if collect is not None:
        for n, key in anchors.items():
            collect[scheme, n].add(key)
        return {}
    if neighbors and not linked:
        for n in numbers.keys() - resolved.keys():
            adjacent = [key for pos in (n-1,n+1) for key in neighbors.get((scheme,pos), ())]
            if (len(adjacent) == 2 and adjacent[0][0] == adjacent[1][0] == season
                    and adjacent[1][1] == adjacent[0][1]+2 and (n-1 in anchors or n+1 in anchors)
                    and all(len(neighbors.get((scheme,pos), ())) == 1 for pos in (n-1,n+1))):
                resolved[n] = (season, adjacent[0][1]+1)
    # Another directly linked edition may confirm both ends of a complete run.
    offsets = {key[1]-n for n, key in anchors.items()}
    if len(offsets) == 1 and set(numbers) == set(range(1, len(numbers)+1)):
        offset, = offsets
        if linked and 1 in anchors and len(numbers) in anchors:
            known_ranges.add((season, offset, len(numbers)))
        elif not linked and (season, offset, len(numbers)) in known_ranges:
            resolved = {n:(season, offset+n) for n in numbers}
    return {n:(numbers[n][0], key, "title" if n in anchors else "title-offset")
            for n,key in resolved.items() if episodes.get(key)}


def apply_aliases(matches, episodes, linked):
    changes = []
    for f, key, method in matches.values():
        codes = f["codes"]
        if codes:
            current = codes[0]["season"], codes[0]["episode"]
            if current == key:
                continue
            if f.get("match_method") or (current in episodes and not (linked and method == "title")):
                return
        changes.append((f, key, method))
    for f, (sn,n), method in changes:
        f["codes"] = [dict(season=sn, episode=n)]
        f["match_method"] = method
        yield method


def numbered_groups(files):
    groups = defaultdict(dict)
    for i, file in enumerate(files):
        if not file["preview"] and len(file["codes"]) == 1:
            code = file["codes"][0]
            if code["season"] and code["episode"]:
                groups[code["season"]][i] = code["episode"]
    return groups



def title_hits(files, group, episodes, *, strict=False):
    """Match the longest unique suffix. Avoid treating a word inside a title as a title."""
    labels = defaultdict(set)
    for key, title in episodes.items():
        name = normalize(title or "")
        if meaningful(name):
            labels[name].add(key)
    hits = {}
    for i in group:
        stem = re.split(r"[/\\]", files[i]["path"])[-1].rsplit(".", 1)[0]
        words = normalize(stem).split()
        for start in range(len(words)):
            candidates = labels.get(" ".join(words[start:]))
            if candidates:
                boundary = not strict or not start or words[start-1][-1].isdigit()
                if not boundary:
                    # An alternate title in parentheses or after a release tag.
                    boundary = any(normalize(stem[m.end():]) == " ".join(words[start:])
                                   for m in re.finditer(r"[(._-]", stem))
                if len(candidates) == 1 and boundary:
                    hits[i] = next(iter(candidates))
                break
    return hits


def alignment(group, hits, episodes):
    """Accept only a unique interval, including closed permutations inside it."""
    candidates = set()
    for sn, offset in {(s, n-group[i]) for i, (s,n) in hits.items()}:
        expected = {i: (sn, n+offset) for i, n in group.items()}
        actual = expected | hits
        if set(actual.values()) != set(expected.values()) or not all(episodes.get(k) for k in actual.values()):
            continue
        candidates.add((sn, offset))
    if len(candidates) == 1:
        return candidates.pop()


def prefer_episode_titles(files, episodes, aliases):
    """Correct a continuous release whose explicit numbering conflicts with title order."""
    groups = defaultdict(list)
    for f in files:
        if f["preview"]:
            continue
        folder, _, name = f["path"].replace("\\", "/").rpartition("/")
        stem = name.rsplit(".", 1)[0]
        tag = re.search(r"(?i)(?<![a-z0-9])(?:s(\d{1,2})[ ._-]*e|(\d{1,2})x)(\d{1,3})\b", stem)
        if not tag:
            continue
        sn = int(tag[1] or tag[2])
        groups[folder, sn].append((int(tag[3]), alias_key(stem[tag.end():]), f))

    proposals = []
    labels = None
    for (_, sn), group in groups.items():
        numbers = {n for n, _, _ in group}
        if len(group) < 2 or numbers != set(range(1, len(group)+1)):
            continue
        if any(len(f["codes"]) != 1 or f.get("match_method") or not label for _, label, f in group):
            continue
        if labels is None:
            labels = defaultdict(set)
            for key, title in episodes.items():
                if not title:
                    continue
                for text in (title, *aliases.get(key, ())):
                    label = alias_key(text)
                    if label and not label.isdigit():
                        labels[label].add(key)
        candidates = {n: labels.get(label, set()) for n, label, _ in group}
        hits = {n: next(iter(keys)) for n, keys in candidates.items() if len(keys) == 1}
        if len(set(hits.values())) != len(hits):
            continue
        resolved = hits.copy()
        for n, keys in candidates.items():
            if len(keys) < 2:
                continue
            adjacent = {key for key in keys if hits.get(n-1) == (key[0], key[1]-1)
                        or hits.get(n+1) == (key[0], key[1]+1)}
            if len(adjacent) == 1:
                resolved[n], = adjacent
        targets = set(resolved.values())
        if len(targets) != len(resolved):
            continue
        # Require a run corroborated by distinct exact titles, not a single coincidence.
        moved = {n for n, key in resolved.items() if key != (sn, n)}
        if not any(n+1 in moved and resolved[n+1] == (resolved[n][0], resolved[n][1]+1)
                   for n in moved):
            continue
        # A split double episode can mimic a shift. Do not lose existing
        # catalogue positions when some files cannot be placed.
        if len(resolved) < len(group):
            original = {(sn, n) for n in numbers if (sn, n) in episodes}
            if not original <= targets or len({s for s, _ in targets}) < 2:
                continue
        proposals.extend((f, resolved.get(n)) for n, _, f in group)

    if not proposals:
        return
    # Another folder may already supply the proposed episode. Apply a release
    # atomically so a partial season shift cannot create duplicate assignments.
    moving = {id(f) for f, _ in proposals}
    occupied = {(c["season"], c["episode"]) for f in files if id(f) not in moving
                for c in f["codes"]}
    for _, key in proposals:
        if key is not None:
            if key in occupied:
                return
            occupied.add(key)
    for f, key in proposals:
        if key is None:
            f["codes"] = []
        else:
            f["codes"] = [dict(season=key[0], episode=key[1])]
            f["match_method"] = "title"
            yield "title"


def root_changes(files, episodes):
    groups = defaultdict(dict)
    for i, file in enumerate(files):
        if file["preview"] or len(file["codes"]) != 1:
            continue
        folder = file["path"].replace("\\", "/").rpartition("/")[0]
        code = file["codes"][0]
        groups[folder, code["season"]][i] = code["episode"]
    changes = {}
    for (_, local), group in groups.items():
        if set(group.values()) != set(range(1, len(group)+1)):
            continue
        hits = title_hits(files, group, episodes)
        if not hits:
            continue
        if set(hits.values()) == {(local, group[i]) for i in hits}:
            interval = (local, 0)
        else:
            interval = alignment(group, hits, episodes)
        if not interval:
            continue
        season, offset = interval
        if interval == (local, 0):
            moved = {i for i, key in hits.items() if key != (local, group[i])}
            if not moved:
                continue
            strict = title_hits(files, moved, episodes, strict=True)
            if moved != strict.keys():
                continue
        else:
            # One matching title must never relocate an entire release.
            aligned = {group[i] for i, key in hits.items() if key == (season, offset+group[i])}
            if len(aligned) < 2 or len(group) not in aligned:
                continue
            if 1 not in aligned:
                # The first title may be absent. Require either every other position
                # or corroboration at both the next file and the end of the season.
                full_tail = aligned == set(range(2, len(group)+1))
                if not full_tail and (2 not in aligned or (season, offset+len(group)+1) in episodes):
                    continue
                if any(group[i] == 1 for i in hits):
                    continue
        for i, n in group.items():
            key = hits.get(i, (season, n+offset))
            if key != (local, n):
                changes[i] = key, "title" if i in hits else "title-offset"
    return changes


def fill_sequence(files, title, episodes):
    """A complete, uniquely numbered pack spanning all seasons of one series."""
    useful = [f for f in files if not f["preview"]]
    if len(useful) != len(episodes) or not episodes:
        return
    keys = sorted(episodes)
    if keys[0] != (1, 1) or keys[-1][0] == 1:
        return
    for (s,n), key in zip(keys, keys[1:]):
        if key not in ((s,n+1), (s+1,1)):
            return
    labels = defaultdict(set)
    for key, name in episodes.items():
        label = normalize(name or "")
        if label and not label.isdigit() and label != normalize(title):
            labels[label].add(key)
    sequence = {}
    confirmed = set()
    conflicts = set()
    title = normalize(title)
    for f in useful:
        stem = normalize(re.split(r"[/\\]", f["path"])[-1].rsplit(".", 1)[0])
        rest = stem[len(title):] if title and stem.startswith(title) else ""
        if rest.startswith(" ") or rest[:1].isdigit():
            stem = rest.strip()
        parsed = parse(stem + ".mkv", title)
        if not parsed:
            return
        n, name, _ = parsed
        if not n or n > len(keys) or n in sequence:
            return
        key = keys[n-1]
        if f["codes"] and f["codes"] != [dict(season=key[0], episode=key[1])]:
            return
        if name in labels and key not in labels[name]:
            return
        sequence[n] = f
        matches = [label for label in labels if " "+label+" " in " "+stem+" "]
        if matches:
            longest = max(matches, key=len)
            if len(labels[longest]) == 1:
                target, = labels[longest]
                if key == target:
                    confirmed.add(key)
                else:
                    conflicts.add(target)
    if not confirmed or conflicts - confirmed:
        return
    for n, f in sequence.items():
        if not f["codes"]:
            s, e = keys[n-1]
            f["codes"] = [dict(season=s, episode=e)]
            f["match_method"] = "sequence"
            yield "sequence"


def release_key(row, local):
    name = re.sub(r"(?i)\s*=\s*csfd.*$", "", row["title"])
    name = re.sub(r"(?i)\bpart\s*\d+\b", "", name)
    return local, normalize(name)


class ReleasePlan:
    """Collect raw numbering in pass one. Derived placements never vote for another move."""

    def __init__(self, title, names, episodes):
        self.labels = defaultdict(set)
        self.lengths = Counter(s for s,n in episodes if episodes[s,n])
        for sn, aliases in names:
            for alias in aliases:
                for part in alias.split("/"):
                    label = normalize(part)
                    if label and label != normalize(title) and not re.fullmatch(
                            r"(?:season|serie|rada|sezona|series|s)? *\d+|\d+ (?:serie|rada|sezona)", label):
                        self.labels[label].add(sn)
        self.blocks = defaultdict(dict)
        self.anchors = defaultdict(set)
        self.swaps = set()
        self.moves = {}
        self.tails = []
        self.episodes = episodes
        self.options = defaultdict(set)

    def season_for(self, name):
        hits = [a for a in self.labels if " "+a+" " in " "+name+" "]
        longest = [a for a in hits if not any(a != x and " "+a+" " in " "+x+" " for x in hits)]
        matches = {s for a in longest for s in self.labels[a]}
        return next(iter(matches)) if len(matches) == 1 else None

    def collect(self, row, linked):
        episodes = self.episodes
        files = row["files"]
        groups = numbered_groups(files)
        if not groups and not linked:
            hints = seasons(row["title"])
            if len(hints) == 1:
                numbers = absolute_numbers(files)
                if numbers:
                    self.tails.append((next(iter(hints)), set(numbers.values())))
        for local, group in groups.items():
            hits = title_hits(files, group, episodes)
            numbers = set(group.values())
            if len(numbers) != len(group):
                continue
            if numbers == set(range(1, len(group)+1)):
                interval = alignment(group, hits, episodes)
                if interval and len(hits) > 1:
                    sn, offset = interval
                    self.anchors[sn, len(group)].add(offset)
                    for i, key in hits.items():
                        if key != (sn, offset+group[i]):
                            self.swaps.add((sn, offset, len(group), group[i]))
            if linked or len(groups) != 1 or len(seasons(row["title"])) > 1:
                continue
            key = release_key(row, local)
            block = self.blocks[local].setdefault(key, {})
            for i, n in group.items():
                block[n] = hits.get(i) if n not in block else False

    def finish(self, offsets, confirmed):
        # A leading pack can fill the gap before explicitly linked seasons.
        for local, releases in self.blocks.items():
            for key, block in releases.items():
                sn = self.season_for(key[1])
                if not sn or sn == local or min(block) != 1 or any(v is not None for v in block.values()):
                    continue
                size = max(block)
                if offsets.get((sn, local+1)) == size and (sn, local+2) in offsets:
                    self.moves[key] = (sn, 0, size, "adjacent")
                elif len(block) == size and len(self.anchors[sn, size]) == 1:
                    pos, = self.anchors[sn, size]
                    self.moves[key] = (sn, pos, size, "season-name")
        for local, ns in self.tails:
            if (1, min(ns)-1) in confirmed and ns == set(range(min(ns), self.lengths[1]+1)):
                self.blocks[local][local, ""] = {n-min(ns)+1:(1,n) for n in ns}
        for sn, total in self.lengths.items():
            if sum(len(positions) for (s,_), positions in self.anchors.items() if s == sn) >= 2:
                self.combine(sn, total)
        for key, choices in self.options.items():
            if len(choices) == 1 and key not in self.moves:
                sn, pos, size = next(iter(choices))
                if (sn, pos) != (key[0], 0):
                    self.moves[key] = (sn, pos, size, "combined")
        self.blocks.clear()
        self.anchors.clear()
        self.options.clear()

    def combine(self, sn, total):
        """Keep all complete paths through consecutive releases, including ambiguous ones."""
        for start in sorted(self.blocks):
            frontier = {(0, 0): set()}
            local = start
            while frontier and local in self.blocks:
                following = defaultdict(set)
                for key, block in self.blocks[local].items():
                    if len(block) != max(block) or False in block.values():
                        continue
                    named = self.season_for(key[1])
                    if named and named != sn:
                        continue
                    hits = {n:v for n,v in block.items() if v}
                    anchor = alignment({n:n for n in block}, hits, self.episodes) if hits else None
                    for (pos, support), history in frontier.items():
                        end = pos+len(block)
                        if end > total:
                            continue
                        if anchor:
                            if anchor != (sn, pos):
                                continue
                        elif any(value != (sn, pos+n) for n,value in hits.items()):
                            continue
                        count = min(2, support+int(bool(anchor and len(hits)>1)))
                        path = history | {(key, pos, len(block))} if not hits else history
                        if end == total and count == 2:
                            for candidate, offset, size in path:
                                self.options[candidate].add((sn, offset, size))
                        elif end < total:
                            following[end, count].update(path)
                frontier = following
                local += 1

    def apply(self, row, episodes):
        for local, group in numbered_groups(row["files"]).items():
            move = self.moves.get(release_key(row, local))
            if not move:
                continue
            sn, pos, size, method = move
            for i, n in group.items():
                f = row["files"][i]
                if f.get("match_method") or n > size or not episodes.get((sn,pos+n)):
                    continue
                if (sn,pos,size,n) in self.swaps:
                    f["codes"] = []
                    continue
                f["codes"] = [dict(season=sn, episode=pos+n)]
                f["match_method"] = method
                yield method

def absolute_numbers(files):
    numbers = {}
    for i, file in enumerate(files):
        if file["preview"]:
            continue
        stem = re.split(r"[/\\]", file["path"])[-1].rsplit(".", 1)[0]
        match = re.match(r"^\D+?\s+-\s+(\d{3,4})\s+-", stem)
        if match:
            numbers[i] = int(match[1])
            if file["codes"] and file["codes"] != [{"season": 1, "episode": numbers[i]}]:
                return {}
    return numbers


def absolute_tail(files, episodes, confirmed):
    if not confirmed:
        return {}
    numbers = absolute_numbers(files)
    ids = set(numbers.values())
    if len(ids) < 5 or min(ids) <= 1 or (1, min(ids)-1) not in confirmed:
        return {}
    end = max((n for (s,n), name in episodes.items() if s == 1 and name), default=0)
    if ids != set(range(min(ids), end+1)) or not all(episodes.get((1,n)) for n in ids):
        return {}
    return {i: ((1,n), "absolute") for i,n in numbers.items() if not files[i]["codes"]}


def recover_by_title_and_number(files, row, title, episodes):
    """Only fill gaps when the number outside the exact title agrees with CSFD."""
    missing = [f for f in files if not f["codes"]]
    if not missing:
        return
    labels = defaultdict(list)
    for key, name in episodes.items():
        label = normalize(name or "")
        if label:
            labels[label].append(key)
    if not labels:
        return
    numeric_labels = [label for label in labels if re.search(r"\b\d+\b", label)]
    occupied = {(c["season"], c["episode"]) for f in row["files"] for c in f["codes"]}
    source = seasons(row["title"])
    proposals = defaultdict(list)
    for f in missing:
        path = f["path"]
        stem = re.split(r"[/\\]", path)[-1].rsplit(".", 1)[0]
        if re.search(r"(?i)\d\s*[-+&]\s*e?\d{1,3}\b|\bs\d+e\d+", stem):
            continue
        text = " " + normalize(stem) + " "
        # A release can use a shorter series name. Only drop the prefix if the
        # whole suffix following the number is a known episode title.
        hits = [label for label in numeric_labels if " " + label + " " in text]
        if not hits:
            match = re.fullmatch(r"(.+?) (\d{1,3}) (.+)", text.strip())
            if not match or match[3] not in labels or not match[1].strip():
                continue
            hits = [match[3]]
        label = max(hits, key=len)
        if len(labels[label]) != 1 or any(" " + h + " " not in " " + label + " " for h in hits):
            continue
        key = labels[label][0]
        hints = seasons(path) or (source if len(source) == 1 else set())
        if key in occupied or (hints and hints != {key[0]}):
            continue
        rest = text.replace(" " + label + " ", " ", 1)
        parsed = parse(rest + ".mkv", normalize(title))
        if parsed and parsed[0] and parsed[0] == key[1]:
            proposals[key].append(f)
    for (sn, number), candidates in proposals.items():
        if len(candidates) == 1:
            candidates[0]["codes"] = [{"season": sn, "episode": number}]
