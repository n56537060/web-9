import { pathToFileURL } from 'node:url';
import { appendFileSync } from 'node:fs';

export const statusUrl = 'https://videoteka-hlaseni.videoteka-2c27ef87.workers.dev/status';

export async function active(request = fetch) {
  const response = await request(statusUrl, {
    redirect: 'error',
    cache: 'no-store',
    signal: AbortSignal.timeout(15000),
  });
  if (!response.ok) throw Error('Cannot check publication lock: ' + response.status);
  const state = await response.json();
  if (state.service !== 'videoteka-stremio' || typeof state.paused !== 'boolean')
    throw Error('Invalid publication status');
  return !state.paused;
}

export async function guard(request) {
  if (!(await active(request))) throw Error('Videotéka is suspended. Publication blocked.');
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const enabled = await active();
  console.log(enabled ? 'Publication enabled' : 'Suspended. Skipping publication.');
  if (process.env.GITHUB_OUTPUT) appendFileSync(process.env.GITHUB_OUTPUT, 'enabled=' + enabled + '\n');
}
