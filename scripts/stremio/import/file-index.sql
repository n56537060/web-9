TRUNCATE links,library;
-- Rebuild the derived file index; source releases remain authoritative.
DELETE FROM files;
INSERT INTO files(torrent_id,ordinal,path,size_label,codes,preview)
SELECT t.id,f.ordinality::integer,f.value->>'path',f.value->>'size_label',coalesce(f.value->'codes','[]'),coalesce((f.value->>'preview')::boolean,false)
FROM torrents t CROSS JOIN LATERAL jsonb_array_elements(t.files) WITH ORDINALITY AS f(value,ordinality);
