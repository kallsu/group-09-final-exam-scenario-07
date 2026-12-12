import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';

test('remaining pages reference packaged assets and local navigation targets', async () => {
  for (const page of ['index.html', 'traces.html']) {
    const html = await readFile(new URL(`../frontend-web/${page}`, import.meta.url), 'utf8');
    for (const [, path] of html.matchAll(/(?:src|href)="(\/[^"#?]+)"/g)) {
      if (path === '/' || path.startsWith('/api/')) continue;
      assert.ok((await readFile(new URL(`../frontend-web${path}`, import.meta.url))).length, path);
    }
    for (const [, id] of html.matchAll(/href="#([^"]+)"/g)) {
      assert.ok(html.includes(`id="${id}"`), `missing navigation target ${id}`);
    }
  }
});

test('personal-record controls, script and preset credentials are removed', async () => {
  const html = await readFile(new URL('../frontend-web/index.html', import.meta.url), 'utf8');
  assert.doesNotMatch(html, /personal-access|personal-actor|personal-records/);
  const group = JSON.parse(await readFile(new URL('../group.yml', import.meta.url), 'utf8'));
  assert.deepEqual(group.commands.frontend_tests, ['node', '--test', 'tests/test_frontend_smoke.mjs']);
});
