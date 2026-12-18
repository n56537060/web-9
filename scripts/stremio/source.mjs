// file_index is the original zero-based HTML torrent-table position, before video filtering.
export function selectFile(index, hash, path) {
  const files=index.torrents?.[hash]?.files;
  if(!files)return null;
  const normalized=path.replaceAll('\\','/').normalize('NFC');
  const normalizedPath=f=>f.path.replaceAll('\\','/').normalize('NFC');
  let matches=files.filter(f=>normalizedPath(f)===normalized);
  if(!matches.length)matches=files.filter(f=>normalizedPath(f).split('/').at(-1)===normalized.split('/').at(-1));
  if(matches.length!==1)return null;
  const file=matches[0];
  return Number.isSafeInteger(file.index)&&file.index>=0?file:null;
}
export function streamFor(source,index) {
  if(source.online) return {url:source.online,name:'SkTonline · '+source.height+'p',description:source.source_title};
  if(!/^[a-f0-9]{40}$/.test(source.torrent_id))return null;
  const file=Number.isSafeInteger(source.file_index)&&source.file_index>=0 ? {index:source.file_index,path:source.path} : selectFile(index,source.torrent_id,source.path);if(!file)return null;
  const quality=/2160p|4k/i.test(source.source_title)?'4K':/1080p/i.test(source.source_title)?'Full HD':/720p/i.test(source.source_title)?'HD':/\b(?:480|576)p\b/i.test(source.source_title)?'SD':'';
  return {infoHash:source.torrent_id,fileIdx:file.index,name:['SKTorrent',quality,source.size_label?.trim().replace('.', ','),source.match_method && source.match_method!=='title'?'odvozené číslování':''].filter(Boolean).join(' · '),
    sources:['dht:'+source.torrent_id,'tracker:udp://tracker.opentrackr.org:1337/announce','tracker:udp://open.stealth.si:80/announce'],
    description:[source.source_title,source.path,`Seedi: ${source.seeds??'?'} · Leechi: ${source.leeches??'?'}`].join('\n'),
    behaviorHints:{bingeGroup:'videoteka-'+source.torrent_id,filename:file.path.split('/').at(-1),videoSize:file.bytes}};
}
