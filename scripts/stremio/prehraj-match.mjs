// SKTorrent displays binary units rounded to one decimal place, even for "GB".
export function matchesSize(label, bytes) {
  const match = /^(\d+)(?:[.,](\d))?\s*([KMGT]?)I?B$/i.exec(String(label ?? '').trim());
  if (!match || !Number.isSafeInteger(bytes) || bytes <= 0) return false;
  const unit = 1024 ** ' KMGT'.indexOf(match[3].toUpperCase() || ' ');
  const tenths = Number(match[1]) * 10 + Number(match[2] ?? 0);
  return tenths > 0 && Math.round(bytes / unit * 10) === tenths;
}

function words(text) {
  return String(text ?? '').normalize('NFD').replace(/\p{M}/gu, '').toLowerCase()
    .replace(/[^\p{L}\d]+/gu, ' ').trim();
}

function stem(name) {
  return name.replace(/\.(?:mkv|avi|mp4|mov|m4v|webm|ts|wmv)$/i, '');
}

function episodeTags(name) {
  return [...name.matchAll(/(?:^|[^a-z0-9])(?:s(\d{1,2})[ ._-]*e|(\d{1,2})x)(\d{1,4})(?!\d)/gi)];
}

function titleMatches(context, filename, candidate, series) {
  const aliases = [context.title, ...(context.aliases ?? [])].map(words).filter(Boolean);
  const original = words(stem(filename));
  const result = words(stem(candidate));
  // Older exports lack aliases. Allow the same original title before release tags.
  const prefix = original.split(/\s+(?:s\d{1,2}e\d+|\d{1,2}x\d+|(?:19|20)\d{2}|web dl|webrip|bluray|bdrip|dvdrip|(?:480|720|1080|2160)p)\b/)[0];
  if (prefix && prefix !== original) aliases.push(prefix);
  return aliases.some(title => {
    if (!result.startsWith(title + ' ') && result !== title) return false;
    const tail = result.slice(title.length).trim();
    if (series) return true;
    return /^(?:(?:19|20)\d{2}|web|webrip|bluray|bdrip|dvdrip|cz|sk|en|4k|(?:480|720|1080|2160)p)\b/.test(tail)
      || result === original;
  });
}

export function matchPrehraj(context, source, items) {
  const filename = source.path.split(/[\\/]/).at(-1);
  const series = Number(context.episode) > 0;
  const sourceTags = series ? episodeTags(filename) : [];
  const expected = sourceTags.length === 1 ? sourceTags[0] : null;
  let best = null, priority = 0;
  for (const item of items) {
    const bytes = Number(item.size);
    if (!matchesSize(source.size_label, bytes) || typeof item.name !== 'string') continue;
    const name = item.name.trim();
    if (/\b(?:trailer|teaser|bonus|sample|ukazka)\b/.test(words(name))) continue;
    const tags = episodeTags(name);
    const rank = name === filename ? 3 : words(stem(name)) === words(stem(filename)) ? 2 : 1;
    if (series) {
      if (!tags.length && rank > 1) {
        if (rank > priority) { best = item; priority = rank; }
        continue;
      }
      if (tags.length !== 1) continue;
      const tag = tags[0];
      // A linked season may use different local file numbers from the catalogue.
      if (expected && (+context.season !== Number(expected[1] ?? expected[2]) ||
          +context.episode !== +expected[3]) && rank === 1) continue;
      if (Number(tag[1] ?? tag[2]) !== Number(expected ? expected[1] ?? expected[2] : context.season)) continue;
      if (+tag[3] !== Number(expected ? expected[3] : context.episode)) continue;
      if (/^(?:\s*[-–+&]\s*(?:e)?\d|[ ._]*e\d)/i.test(name.slice(tag.index + tag[0].length))) continue;
    } else {
      const years = words(name).match(/\b(?:19|20)\d{2}\b/g) ?? [];
      if (tags.length || ((rank === 1 || years.length) && !years.includes(String(context.year)))) continue;
    }
    if (rank === 1 && !titleMatches(context, filename, name, series)) continue;
    // Keep API order on ties, including distinct byte counts in one rounded bucket.
    if (rank > priority) { best = item; priority = rank; }
  }
  return best;
}
