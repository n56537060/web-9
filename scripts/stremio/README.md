# Static Stremio catalogue

This is independent of the existing Docker player and `videoteka-catalog` Pages site.
Only search uses a Pages Function. No server-side playback, SKTorrent account, cookies, or passkeys.
The existing trial addon is unchanged.

## Data flow

1. SKTorrent `catalog.yml` exports stored HTML. Each video has `file_index`: its zero-based position among **all** file-table rows, excluding the table header. Subtitle/text rows and empty filenames still occupy positions. This is additive schema v1; existing importers retain their behavior.
2. `stremio.yml` downloads complete published CSFD and SKTorrent catalogue releases using the existing `publish_catalog.py`. SHA256, byte sizes, row counts, and repository counts are checked.
3. An isolated PostgreSQL 17 service exists only for this build. The `import/` scripts are the unchanged catalogue importer/link rules from `videoteka-mvp` at commit `40a7bda`. No connection to the user's database or watch history. Update this copy explicitly if matching rules change.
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

Each build exports two static search indices containing small Stremio previews and normalized title aliases from CSFD. There are no torrents, credentials or user data in these indices. The Function loads an index through ASSETS once per warm isolate, ranks exact/prefix/substring/token matches, preserves newest-first ties and returns up to 100 results with skip pagination. Cold isolates reload the deployment's index; failed loads return 503 and can retry. Search responses allow CORS and cache for five minutes. No external source is queried. Reinstall the addon if the client keeps its old manifest.
