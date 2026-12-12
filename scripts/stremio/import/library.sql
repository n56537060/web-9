TRUNCATE library;
WITH first_seen AS (
 SELECT l.title_id,l.season,l.episode,min(t.added) available_at
 FROM links l JOIN files f ON f.id=l.file_id JOIN torrents t ON t.id=f.torrent_id GROUP BY 1,2,3
), availability AS MATERIALIZED (
 SELECT title_id,max(available_at) available_at,count(*) FILTER(WHERE episode>0)::integer episodes,
 (array_agg(season ORDER BY available_at DESC,season DESC,episode DESC))[1] latest_season,
 (array_agg(episode ORDER BY available_at DESC,season DESC,episode DESC))[1] latest_episode
 FROM first_seen GROUP BY title_id
), source_counts AS (
 SELECT title_id,count(DISTINCT f.torrent_id)::integer sources FROM links l JOIN files f ON f.id=l.file_id GROUP BY title_id
)
INSERT INTO library(title_id,title,rating,year,kind,poster,genres,search_text,available_at,sources,episodes,latest_season,latest_episode) SELECT t.id,t.title,t.rating,t.year,t.kind,t.poster,t.genres,lower(t.title||' '||array_to_string(t.aliases,' ')),a.available_at,s.sources,a.episodes,a.latest_season,a.latest_episode
FROM availability a JOIN titles t ON t.id=a.title_id JOIN source_counts s ON s.title_id=t.id
;
