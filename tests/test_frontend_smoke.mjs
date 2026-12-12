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


test('SHOP-01 dashboard contains required telemetry cards', async () => {
  const html = await readFile(
    new URL('../frontend-web/index.html', import.meta.url),
    'utf8'
  );

  assert.match(html, /SHOP-01 Dashboard/);

  for (const field of [
    'shelf_weight',
    'customer_count',
    'product_code'
  ]) {
    assert.ok(html.includes(`id="${field}"`));
  }
});

test('dashboard provides event ID lookup', async () => {
  const html = await readFile(
    new URL('../frontend-web/index.html', import.meta.url),
    'utf8'
  );

  for (const id of [
    'event-search',
    'event-id',
    'event-result'
  ]) {
    assert.ok(html.includes(`id="${id}"`));
  }
});

test('dashboard includes responsive mobile styling', async () => {
  const css = await readFile(
    new URL('../frontend-web/assets/styles/main.css', import.meta.url),
    'utf8'
  );

  assert.match(css, /@media\s*\(max-width:\s*500px\)/);
  assert.match(css, /overflow-wrap:\s*anywhere/);
  assert.match(css, /\.shop-readings/);
});

test('product information is known for P-01 and only for catalogue codes', async () => {
  const {productInfo} = await import('../frontend-web/scripts/products.js');
  const product = productInfo('P-01');
  assert.ok(product.name && product.description);
  for (const code of ['P-99', '', null, 'constructor']) assert.equal(productInfo(code), null);
});

test('trace outcomes include suppressed', async () => {
  const html = await readFile(new URL('../frontend-web/traces.html', import.meta.url), 'utf8');
  assert.match(html, /<option>suppressed<\/option>/);
});
