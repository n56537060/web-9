TRUNCATE links;
CREATE TEMP TABLE candidates ON COMMIT DROP AS
SELECT f.*,t.added,t.title source_title,t.csfd_ids[1] primary_id,c.id linked_id,c.kind linked_kind,c.season linked_season,c.episode linked_episode,r.id root_id,r.kind root_kind,
 count(*) FILTER(WHERE NOT f.preview) OVER(PARTITION BY t.id) video_count
FROM files f JOIN torrents t ON t.id=f.torrent_id JOIN titles c ON c.id=t.csfd_ids[1] JOIN titles r ON r.id=coalesce(c.series_id,c.id)
WHERE cardinality(t.csfd_ids)=1 AND NOT EXISTS (
 SELECT 1 FROM unnest(t.other_csfd_ids) x LEFT JOIN titles other ON other.id=x WHERE other.id IS NULL OR coalesce(other.series_id,other.id)<>r.id
);
-- A film with several unclassified files may be a collection or multipart feature: keep unresolved.
INSERT INTO links(file_id,title_id)
SELECT id,root_id FROM candidates WHERE NOT preview AND video_count=1 AND jsonb_array_length(codes)=0
AND root_kind NOT ILIKE '%seri%' AND root_kind NOT IN ('série','epizoda');
-- Series file codes remain usable even when the CSFD episode page is absent.
INSERT INTO links(file_id,title_id,season,episode)
SELECT DISTINCT c.id,c.root_id,(code->>'season')::integer,(code->>'episode')::integer
FROM candidates c CROSS JOIN LATERAL jsonb_array_elements(c.codes) code
WHERE NOT preview AND (root_kind ILIKE '%seri%' OR linked_kind IN ('série','epizoda'))
AND (linked_episode IS NULL OR linked_episode=(code->>'episode')::integer)
AND (linked_season IS NULL OR linked_season=(code->>'season')::integer)
ON CONFLICT DO NOTHING;
-- An explicit episode reference can resolve a single unnamed file.
INSERT INTO links(file_id,title_id,season,episode,episode_id)
SELECT id,root_id,coalesce(linked_season,1),linked_episode,linked_id FROM candidates
WHERE NOT preview AND video_count=1 AND linked_episode IS NOT NULL AND jsonb_array_length(codes)=0
ON CONFLICT DO NOTHING;
WITH episodes AS (
 SELECT coalesce(t.series_id,t.parent_id) root_id,coalesce(t.season,p.season,1) season,t.episode,min(t.id) id
 FROM titles t LEFT JOIN titles p ON p.id=t.parent_id WHERE t.episode IS NOT NULL
 GROUP BY 1,2,3 HAVING count(*)=1
)
UPDATE links l SET episode_id=e.id FROM episodes e WHERE l.title_id=e.root_id AND l.season=e.season AND l.episode=e.episode;
