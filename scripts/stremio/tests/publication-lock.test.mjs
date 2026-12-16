import test from 'node:test';
import assert from 'node:assert/strict';
import { active, guard } from '../publication-lock.mjs';

test('publication requires an explicit active status and stops during a release', async () => {
  let paused = false;
  const check = () => Response.json({ service: 'videoteka-stremio', paused });
  await guard(check);
  paused = true;
  assert.equal(await active(check), false);
  await assert.rejects(guard(check), /suspended/);
  for (const response of [
    new Response('error', { status: 503 }),
    new Response(''),
    Response.json({}),
    Response.json({ service: 'videoteka-stremio', paused: 'false' }),
  ])
    await assert.rejects(guard(() => response));
  await assert.rejects(
    guard(() => {
      throw Error('offline');
    }),
  );
});
