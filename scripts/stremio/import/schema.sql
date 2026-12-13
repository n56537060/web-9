CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public;
CREATE TABLE IF NOT EXISTS releases(source text, tag text, asset text, sha256 text, records bigint, PRIMARY KEY(source,tag,asset));
CREATE TABLE IF NOT EXISTS titles(id bigint PRIMARY KEY,url text NOT NULL,title text NOT NULL,rating smallint CHECK(rating BETWEEN 0 AND 100),kind text,year integer,parent_id bigint,series_id bigint,season integer,episode integer,aliases text[] NOT NULL DEFAULT '{}',genres text[] NOT NULL DEFAULT '{}',poster text);
CREATE INDEX IF NOT EXISTS titles_hierarchy ON titles(series_id,season,episode);
CREATE TABLE IF NOT EXISTS torrents(id text PRIMARY KEY,url text NOT NULL,title text NOT NULL,added date NOT NULL,category integer,csfd_ids bigint[] NOT NULL,other_csfd_ids bigint[] NOT NULL,observed_at timestamptz,files jsonb NOT NULL);
CREATE TABLE IF NOT EXISTS files(id bigserial PRIMARY KEY,torrent_id text NOT NULL REFERENCES torrents(id),ordinal integer NOT NULL,path text NOT NULL,size_label text,codes jsonb NOT NULL,preview boolean NOT NULL,UNIQUE(torrent_id,ordinal));
CREATE TABLE IF NOT EXISTS links(file_id bigint REFERENCES files(id),title_id bigint REFERENCES titles(id),season integer NOT NULL DEFAULT 0,episode integer NOT NULL DEFAULT 0,episode_id bigint REFERENCES titles(id),PRIMARY KEY(file_id,title_id,season,episode));
CREATE INDEX IF NOT EXISTS links_title ON links(title_id,season,episode);
CREATE TABLE IF NOT EXISTS library(title_id bigint PRIMARY KEY REFERENCES titles(id),title text NOT NULL,rating smallint,year integer,kind text,poster text,genres text[],search_text text NOT NULL,available_at date NOT NULL,sources integer NOT NULL,episodes integer NOT NULL);
CREATE INDEX IF NOT EXISTS library_recent ON library(available_at DESC,title_id);
CREATE INDEX IF NOT EXISTS library_search ON library USING gin(search_text gin_trgm_ops);

ALTER TABLE torrents ADD COLUMN IF NOT EXISTS seeds integer CHECK(seeds>=0);
ALTER TABLE torrents ADD COLUMN IF NOT EXISTS leeches integer CHECK(leeches>=0);

ALTER TABLE library ADD COLUMN IF NOT EXISTS latest_season integer;
ALTER TABLE library ADD COLUMN IF NOT EXISTS latest_episode integer;

ALTER TABLE titles ADD COLUMN IF NOT EXISTS description text;
ALTER TABLE titles ADD COLUMN IF NOT EXISTS runtime text;
ALTER TABLE titles ADD COLUMN IF NOT EXISTS cast_members jsonb NOT NULL DEFAULT '[]';
ALTER TABLE titles ADD COLUMN IF NOT EXISTS directors jsonb NOT NULL DEFAULT '[]';

ALTER TABLE titles ADD COLUMN IF NOT EXISTS background text;
ALTER TABLE titles ADD COLUMN IF NOT EXISTS thumbnail text;
ALTER TABLE titles ADD COLUMN IF NOT EXISTS released date;
