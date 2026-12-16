import { page } from './report-page.mjs';

export const projects = ['videoteka-stremio', ...[0, 1, 2, 3].map((i) => 'videoteka-stremio-' + i)];
const lock = (db) => db.prepare('SELECT report_id, since FROM suspension WHERE singleton=1').first();
const baseHeaders = {
  'cache-control': 'no-store',
  'referrer-policy': 'same-origin',
  'x-content-type-options': 'nosniff',
  'content-security-policy':
    "default-src 'none'; script-src https://challenges.cloudflare.com; frame-src https://challenges.cloudflare.com; style-src 'unsafe-inline'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'",
};
const html = (view, env, record, status = 200) =>
  new Response(page(view, env, record), {
    status,
    headers: { ...baseHeaders, 'content-type': 'text/html;charset=utf-8' },
  });

export async function register(db, payload, now = Date.now()) {
  const id = 'VR-' + crypto.randomUUID().toUpperCase();
  await db.batch([
    db
      .prepare('INSERT INTO reports(id, submitted, payload) VALUES(?,?,?)')
      .bind(id, now, JSON.stringify(payload)),
    db.prepare('INSERT OR IGNORE INTO suspension(singleton, report_id, since) VALUES(1,?,?)').bind(id, now),
  ]);
  return { report_id: id, since: now };
}

export async function reconcile(env, request = fetch) {
  const state = await lock(env.DB);
  if (!state) return;
  async function replace(project) {
    async function api(path, body) {
      const response = await request(
        'https://api.cloudflare.com/client/v4/accounts/' + env.ACCOUNT + '/pages/projects/' + project + path,
        {
          headers: { Authorization: 'Bearer ' + env.PAGES_TOKEN },
          method: body ? 'POST' : 'GET',
          body,
          redirect: 'error',
          signal: AbortSignal.timeout(10000),
        },
      );
      if (!response.ok) throw Error('Pages HTTP ' + response.status);
      const data = await response.json();
      if (!data.success) throw Error('Pages operation failed');
      return data.result;
    }
    const last = await env.DB.prepare('SELECT * FROM replacements WHERE project=?').bind(project).first();
    const marker = 'videoteka-paused-' + state.report_id;
    const current = (await api('')).canonical_deployment;
    if (current?.deployment_trigger?.metadata?.commit_message === marker) return;
    if (last?.report_id === state.report_id && Date.now() - last.started < 90000) return;
    const form = new FormData();
    form.set('manifest', '{}');
    form.set('branch', 'main');
    form.set('commit_message', marker);
    form.set(
      '_redirects',
      new Blob(['/* ' + env.ORIGIN + '/pozastaveno 302\n'], { type: 'text/plain' }),
      '_redirects',
    );
    if ((await lock(env.DB))?.report_id !== state.report_id) return;
    const deployment = await api('/deployments', form);
    if (deployment.environment !== 'production' || !deployment.id) throw Error('Unexpected deployment');
    await env.DB.prepare(
      'INSERT OR REPLACE INTO replacements(project,report_id,deployment,started) VALUES(?,?,?,?)',
    )
      .bind(project, state.report_id, deployment.id, Date.now())
      .run();
  }
  const results = await Promise.allSettled(projects.map(replace));
  const failures = projects.filter((_, i) => results[i].status === 'rejected');
  if (failures.length) throw Error('Suspension pending for ' + failures.join(','));
}

export function identify(value) {
  if (!value || value.length > 2048 || !URL.canParse(value)) return null;
  const u = new URL(value);
  if (!['https:', 'http:'].includes(u.protocol) || u.username || u.password || u.port) return null;
  const host = u.hostname.replace(/^www\./, '');
  if (host === 'sktorrent.eu' && u.pathname === '/torrent/details.php') {
    const hash = u.searchParams.get('id');
    if (/^[a-f0-9]{40}$/i.test(hash)) return { torrent: hash.toLowerCase() };
  }
  if (['csfd.cz', 'csfd.sk'].includes(host)) {
    const parts = [...u.pathname.matchAll(/\/(?:film\/)?([1-9]\d{0,9})(?=-|\/|$)/g)];
    if (u.pathname.startsWith('/film/') && parts.length) return { csfd: parts.at(-1)[1] };
  }
  if (/^videoteka-stremio(?:-[0-3])?\.pages\.dev$/.test(host)) {
    const item = /^\/(?:meta|stream)\/(?:movie|series)\/vt[0-3]-([1-9]\d{0,9})(?::\d+:\d+)?\.json$/.exec(
      u.pathname,
    );
    if (item) return { csfd: item[1] };
  }
  return null;
}

async function submit(req, env, ctx) {
  if (
    req.headers.get('origin') !== env.ORIGIN ||
    req.headers.get('content-type')?.split(';')[0] !== 'application/x-www-form-urlencoded'
  )
    return html('invalid', env, null, 403);
  if (!req.body || Number(req.headers.get('content-length')) > 65536) return html('invalid', env, null, 413);
  let body = '';
  const decoder = new TextDecoder();
  for await (const part of req.body) {
    body += decoder.decode(part, { stream: true });
    if (body.length > 65536) return html('invalid', env, null, 413);
  }
  const fields = new URLSearchParams(body + decoder.decode());
  const source = identify(fields.get('url'));
  const reason = fields.get('reason');
  const t = fields.get('cf-turnstile-response');
  if (
    !source ||
    !['copyright', 'licence', 'incorrect'].includes(reason) ||
    !t ||
    t.length > 2048 ||
    fields.get('truth') !== 'on'
  )
    return html('invalid', env, null, 400);
  const payload = { ...source, reason };
  const check = await fetch('https://challenges.cloudflare.com/turnstile/v0/siteverify', {
    method: 'POST',
    body: new URLSearchParams({ secret: env.TURNSTILE_SECRET, response: t }),
    signal: AbortSignal.timeout(10000),
  });
  const proof = await check.json();
  if (
    !check.ok ||
    !proof.success ||
    proof.hostname !== new URL(env.ORIGIN).hostname ||
    proof.action !== 'report'
  )
    return html('invalid', env, null, 400);
  const receipt = await register(env.DB, payload);
  ctx.waitUntil(reconcile(env));
  return html('thanks', env, receipt);
}

export default {
  async fetch(req, env, ctx) {
    const url = new URL(req.url);
    if (url.origin !== env.ORIGIN) return new Response('Not found', { status: 404 });
    try {
      if (req.method === 'POST' && url.pathname === '/hlaseni') {
        if (!env.PAGES_TOKEN || !env.TURNSTILE_SECRET || env.OPEN !== 'yes')
          return new Response('Dočasně nedostupné', { status: 503 });
        return await submit(req, env, ctx);
      }
      if (!['GET', 'HEAD'].includes(req.method)) return new Response(null, { status: 405 });
      if (url.pathname === '/status')
        return Response.json(
          { service: projects[0], paused: !!(await lock(env.DB)) },
          { headers: baseHeaders },
        );
      if (url.pathname === '/prava' || url.pathname === '/') return html('form', env);
      if (url.pathname === '/pozastaveno') {
        const state = await lock(env.DB);
        return state ? html('stop', env, state, 503) : html('form', env);
      }
      return new Response('Not found', { status: 404 });
    } catch {
      return new Response('Služba je dočasně nedostupná. Zkuste to znovu později.', {
        status: 503,
        headers: baseHeaders,
      });
    }
  },
  async scheduled(event, env) {
    if (new Date(event.scheduledTime).getUTCMinutes() === 0)
      await env.DB.prepare('DELETE FROM reports WHERE submitted < ?')
        .bind(Date.now() - 90 * 86400000)
        .run();
    await reconcile(env);
  },
};
