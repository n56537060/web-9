# Static Stremio catalogue

This is independent of the existing Docker player and `videoteka-catalog` Pages site.
Only search uses a Pages Function. No server-side playback, SKTorrent account, cookies, or passkeys.
The existing Docker player and its watch history are unchanged.

## Data flow

1. SKTorrent `catalog.yml` exports stored HTML. Each video has `file_index`: its zero-based position among **all** file-table rows, excluding the table header. Subtitle/text rows and empty filenames still occupy positions. This is additive schema v1; existing importers retain their behavior.
2. `stremio.yml` downloads complete published CSFD and SKTorrent catalogue releases using the existing `publish_catalog.py`. SHA256, byte sizes, row counts, and repository counts are checked.
3. An isolated PostgreSQL 17 service exists only for this build. The `import/` scripts extend the catalogue importer and retain the link rules from `videoteka-mvp` at commit `40a7bda`. No connection to the user's database or watch history. Update this copy explicitly if matching rules change.
4. `export_snapshot.py` joins linked records and reads `file_index` from the original torrent JSON. It never uses the filtered `files.ordinal` as a torrent index. Missing indices fail the build: regenerate the SKTorrent release first.
5. The static addon is built into a root and four data sites listed in `sites.json`. Movies have metadata and stream files; series embed streams in their episode metadata. Catalogues are newest-first, 100 items per page; search is served separately by the root Function. CSFD ratings are described as CSFD, not IMDb. Seed/leech counts are historical observations.
6. All sites are checked against 20,000 files and 25 MiB per file before deployment. Data sites deploy first, the root last. Cloudflare cannot atomically deploy multiple projects; updates can briefly show data from adjacent catalogue versions. Existing data sites are not deleted on a failed deployment.

## Automation

Workflow: **Export static Stremio catalogue** (`.github/workflows/stremio.yml`).

- Manual run defaults to build + downloadable `stremio-static-sites` artifact only.
- Manual `deploy=true` additionally creates/deploys the separate Pages projects.
- Set repository variable `STREMIO_ENABLED=true` to automatically build and publish after successful **Publish video catalogue to Cloudflare Pages** runs. This follows the existing daily release/publication cycle.
- Reuses `CLOUDFLARE_API_TOKEN` (Pages Write) and `CLOUDFLARE_ACCOUNT_ID` secrets already in web-0. GitHub token only downloads release assets. No SKTorrent secret is read.
- First build requires a new SKTorrent release containing `file_index`.
- Installation URL after deployment: `https://videoteka-stremio.pages.dev/manifest.json`.

Shard count is part of the stable addon identifiers. Do not casually change it on an installed addon.
Failed exports never deploy. Older releases without indices are intentionally rejected, rather than silently publishing a small sample or playing the largest file of a series pack.

## Tests

```sh
python3 -m unittest discover -s scripts/tests
node --test scripts/stremio/tests/*.test.mjs
```

The initial parser was additionally checked against 455 stored HTML pages and actual torrent metadata: 1,757 exported video indices matched, including non-video files and series packs.

## Search
The root Pages deployment includes a search-only Function (`search-worker.mjs`, emitted as `_worker.js`). `_routes.json` invokes it only for `/catalog/{movie,series}/search/*`; all existing catalogue pages, metadata and streams remain static. The manifest advertises separate search catalogues with required `search`.

Each build bundles title previews, normalized aliases and a compact trigram posting index into the Function. Search makes no index fetch or other network call. For each query it chooses the smallest posting list from the query words, then verifies aliases and ranks exact/prefix/substring/token matches. This preserves arbitrary token order, matches inside any word, newest-first ties and skip pagination (100 results). Queries containing only one- or two-character words fall back to scanning the bundled aliases. Postings are built during export and decoded once per isolate, not per request. No additional Pages projects are needed. Search responses allow CORS and cache for five minutes. No external source is queried. Reinstall the addon if the client keeps its old manifest.

## Detail metadata
The CSFD catalogue includes the stored synopsis (with attribution), runtime, cast and directors with profile links. The disposable importer preserves these optional fields; older releases remain readable. Stremio emits them only in static detail responses, with genre/actor/director links. Catalogue previews and bundled search data exclude descriptions and credits. Runtime is duration only: no CSFD score is disguised as IMDb or appended to runtime. The CSFD JSONL release adds only media URLs and premiere dates, not image binaries.

A local Stremio Web test confirmed that arbitrary runtime text is rendered verbatim, but ratings in that field are intentionally not enabled. Television/mobile rendering was not tested.

## Poster batches and episode imagery
The prepare job links the catalogue once, exports a snapshot and divides only its rated poster URLs into batches of at most 500 unique images. Four matrix jobs may run concurrently, with two bounded download threads per job. Each job caches originals by URL and rendered WebP by URL, rating and renderer version, and publishes a checksummed batch artifact. Missing images retain their original poster URL and appear in the fallback count; missing batch artifacts fail publication. The publish job only assembles and validates artifacts; it never downloads or renders posters.

Posters use the approved top-right solid CSFD-colour badge and 420x630 WebP output. They are distributed across the existing root and four data projects, counting images against each project's file budget. Metadata IDs keep their original four-shard scheme. No additional Pages project is created for posters. Cache eviction may cause a later batch to download its originals again.

Stored CSFD overview galleries supply wide backgrounds and episode thumbnails. These remain direct CDN URLs. Episode metadata is joined through the existing unambiguous `episode_id`; the image falls back to the parent season or series. Episode synopsis and runtime never fall back to the series total. Release dates come only from the overview's premiere box (earliest valid date); missing dates are omitted, never replaced with torrent availability or a fabricated January 1.

Intermediate artifacts expire after one day and are removed after successful publication; the rendered images remain on Pages and in the job cache. A manual non-deploy build retains the complete downloadable site artifact for one day.
