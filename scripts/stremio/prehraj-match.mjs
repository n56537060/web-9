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

export function fallbackQuery(context) {
  const title = words(context.title);
  if (!title) return '';
  if (!context.episode) return context.year ? title + ' ' + context.year : '';
  const code = 's' + String(context.season).padStart(2,'0') + 'e' + String(context.episode).padStart(2,'0');
  return title + ' ' + (words(context.episodeTitle) || code);
}

// A bare episode number (even repeated in several formats) is not a title.
export function episodeFilenames(names) {
  const numbering = /^(?:\d+|s\d+(?:e\d+)?|e\d+|ep\d+|\d+x\d+|e|ep|dil|cast|epizoda|episode|part|x)$/;
  const labels = new Set();
  let query = '';
  for (const name of names) {
    const label = words(stem(name));
    if (!label.split(' ').some(token => /\p{L}/u.test(token) && !numbering.test(token))) continue;
    labels.add(label);
    // Some releases lost "en" inside words. Use only the first changed name.
    if (!query) {
      const altered = label.replace(/(?<=[a-z])en(?=[a-z])/g, '');
      if (altered !== label) query = altered;
    }
  }
  return {labels:[...labels],query};
}

// Last resort for another encode. Require a numbered filename with a real
// episode label, plus independent evidence for the series in the result.
export function alternateEpisode(context, labels, items) {
  if (!(context.episode > 0) || !labels?.length) return null;
  const titles = [context.title,...(context.aliases ?? [])].map(words).filter(Boolean);
  const has = (text, part) => (' '+text+' ').includes(' '+part+' ');
  const valid = labels.filter(label => {
    const m = /^(?:(?:s(\d+)e|(\d+)x)|(?:ep?|dil|epizoda|episode) ?)?(\d+) (.+)$/.exec(label);
    if (!m || +m[3] !== +context.episode) return false;
    if ((m[1] || m[2]) && Number(m[1] ?? m[2]) !== +context.season) return false;
    return /\p{L}/u.test(m[4]) && !titles.some(t => has(m[4],t))
      && !/^(?:\d+|cz|sk|en|dabing|hd|sd|\d+p)(?: (?:\d+|cz|sk|en|dabing|hd|sd|\d+p))*$/.test(m[4]);
  });
  if (!valid.length) return null;
  for (const item of items) {
    if (typeof item.name !== 'string' || !Number.isSafeInteger(+item.size) || +item.size <= 0) continue;
    const text = words(stem(item.name));
    if (/\b(?:trailer|teaser|bonus|sample|ukazka)\b/.test(text)) continue;
    const tags = episodeTags(item.name);
    if (tags.length > 1 || tags.some(tag => Number(tag[1] ?? tag[2]) !== +context.season ||
        +tag[3] !== +context.episode || /^(?:\s*[-–+&]\s*e?\d|[ ._]*e\d)/i.test(item.name.slice(tag.index+tag[0].length)))) continue;
    if (titles.some(t => has(text,t)) && valid.some(label => has(text,label))) return item;
  }
  return null;
}

export function matchPrehraj(context, source, items) {
  const filename = source.path.split(/[\\/]/).at(-1);
  const series = Number(context.episode) > 0;
  const sourceTags = series ? episodeTags(filename) : [];
  const expected = sourceTags.length === 1 ? sourceTags[0] : null;
  const episode = series && words(context.episodeTitle);
  const titles = series ? [context.title,...(context.aliases ?? [])].map(words).filter(Boolean) : [];
  let best = null, priority = 0;
  for (const item of items) {
    const bytes = Number(item.size);
    if (!matchesSize(source.size_label, bytes) || typeof item.name !== 'string') continue;
    const name = item.name.trim();
    if (/\b(?:trailer|teaser|bonus|sample|ukazka)\b/.test(words(name))) continue;
    const tags = episodeTags(name);
    let rank = name === filename ? 5 : words(stem(name)) === words(stem(filename)) ? 4 : 1;
    if (series && rank === 1) {
      const text = ' ' + words(stem(name)) + ' ';
      const hasSeries = titles.some(t => text.includes(' ' + t + ' '));
      const hasEpisode = episode && text.includes(' ' + episode + ' ');
      if (hasSeries && hasEpisode) rank = 3;
      else if (hasSeries && context.fileLabels?.some(label => text.includes(' ' + label + ' '))) rank = 2.5;
      else if (hasEpisode) rank = 2;
      else if (hasSeries && context.alteredLabel && text.includes(' ' + context.alteredLabel + ' ')) rank = 1.5;
    }
    if (series) {
      if (tags.length > 1 || (tags.length && /^(?:\s*[-–+&]\s*(?:e)?\d|[ ._]*e\d)/i.test(name.slice(tags[0].index + tags[0][0].length)))) continue;
      if ((!tags.length && rank > 1) || (rank > 1 && rank <= 3)) {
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
