import { test } from 'node:test';
import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import { readFileSync } from 'node:fs';
import worker, { projects, reconcile, register, identify } from '../report-worker.mjs';

function environment() {
  const db = new DatabaseSync(':memory:');
  db.exec(readFileSync(new URL('../reports.sql', import.meta.url), 'utf8'));
  return {
    OPEN: 'yes',
    PAGES_TOKEN: 'test',
    TURNSTILE_SECRET: 'test',
    ORIGIN: 'https://test.example',
    SITE_KEY: 'key',
    CONTACT: 'owner@example.org',
    CONTROLLER: 'Test',
    DB: {
      prepare(sql) {
        const stmt = db.prepare(sql);
        return {
          first: () => stmt.get(),
          bind(...a) {
            return { first: () => stmt.get(...a), run: () => stmt.run(...a) };
          },
        };
      },
      batch: (q) => q.map((s) => s.run()),
    },
  };
}
const get = (env, path) => worker.fetch(new Request(env.ORIGIN + path), env, {});
test('lock is independent of request expiry, repeated notices and late deployments', async () => {
  const env = environment();
  const calls = [],
    markers = new Map();
  async function api(url, options) {
    const project = new URL(url).pathname.split('/')[7];
    assert.ok(projects.includes(project));
    if (options.method === 'POST') {
      calls.push(project);
      assert.equal(options.body.get('branch'), 'main');
      assert.equal(await options.body.get('_redirects').text(), '/* https://test.example/pozastaveno 302\n');
      markers.set(project, options.body.get('commit_message'));
      return Response.json({ success: true, result: { environment: 'production', id: 'test' } });
    }
    return Response.json({
      success: true,
      result: {
        canonical_deployment: { deployment_trigger: { metadata: { commit_message: markers.get(project) } } },
      },
    });
  }
  await reconcile(env, api);
  assert.equal(calls.length, 0);
  const a = await register(env.DB, { name: 'not public' }, 0);
  await register(env.DB, { name: 'second' }, 1);
  await reconcile(env, api);
  assert.equal(calls.length, 5);
  await reconcile(env, api);
  assert.equal(calls.length, 5);
  markers.delete(projects[0]);
  env.DB.prepare('UPDATE replacements SET started=?').bind(0).run();
  await reconcile(env, api);
  assert.equal(calls.length, 6);
  assert.equal(calls.at(-1), projects[0]);
  env.DB.prepare('DELETE FROM reports WHERE submitted<?').bind(100).run();
  const notice = await (await get(env, '/pozastaveno')).text();
  assert.ok(notice.includes(a.report_id));
  assert.doesNotMatch(notice, /not public|second/);
  assert.equal((await (await get(env, '/status')).json()).paused, true);
});
test('invalid notices leave service running and valid submission pauses without review', async (t) => {
  const env = environment();
  const page = await (await get(env, '/prava')).text();
  assert.match(page, /cf-turnstile/);
  assert.doesNotMatch(page, /textarea|name="(name|org|email)"|\{\{contact/);
  assert.doesNotMatch(page, /Lokální|undefined|\{\{/);
  const send = (data, ctx = {}) =>
    worker.fetch(
      new Request(env.ORIGIN + '/hlaseni', {
        method: 'POST',
        headers: { Origin: env.ORIGIN },
        body: new URLSearchParams(data),
      }),
      env,
      ctx,
    );
  assert.equal((await send({})).status, 400);
  const report = {
    name: 'Private person',
    email: 'person@example.org',
    work: 'test',
    url: 'https://www.csfd.cz/film/123456-demo/?email=person@example.org',
    reason: 'copyright',
    truth: 'on',
    'cf-turnstile-response': 'test',
  };
  let ok = false;
  t.mock.method(globalThis, 'fetch', async (url) =>
    url.includes('siteverify')
      ? Response.json({ success: ok, action: 'report', hostname: 'test.example' })
      : Response.json({ success: true, result: { id: 'demo', environment: 'production' } }),
  );
  assert.equal((await send(report)).status, 400);
  assert.equal((await (await get(env, '/status')).json()).paused, false);
  ok = true;
  const pending = [];
  const receipt = await send(report, { waitUntil: (p) => pending.push(p) });
  await Promise.all(pending);
  const row = env.DB.prepare('SELECT payload FROM reports').first();
  assert.deepEqual(JSON.parse(row.payload), { csfd: '123456', reason: 'copyright' });
  assert.match(await receipt.text(), /Hlášení přijato/);
  assert.equal((await get(env, '/pozastaveno')).status, 503);
  assert.equal((await (await get(env, '/status')).json()).paused, true);
});
test('only recognised IDs survive, not query strings or contact data', () => {
  assert.deepEqual(
    identify('https://sktorrent.eu/torrent/details.php?id=' + 'a'.repeat(40) + '&user=hidden'),
    { torrent: 'a'.repeat(40) },
  );
  assert.deepEqual(identify('https://www.csfd.cz/film/42-series/123-episode/prehled/'), { csfd: '123' });
  for (const value of [
    'https://evil.example/film/1',
    'https://csfd.cz/user/1',
    'https://sktorrent.eu/torrent/details.php?id=invalid',
    'javascript:alert(1)',
  ])
    assert.equal(identify(value), null);
});
