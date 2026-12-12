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

test('SHOP-01 dashboard contains all four actuator controls', async () => {
  const html = await readFile(
    new URL('../frontend-web/index.html', import.meta.url),
    'utf8'
  );

  const controls = [
    ['camera shutter', 'close shutter'],
    ['product display', 'show P-01'],
    ['shelf indicator', 'turn indicator on'],
    ['entrance display', 'show full']
  ];

  for (const [actuator, command] of controls) {
    assert.ok(html.includes(`data-actuator="${actuator}"`));
    assert.ok(html.includes(`data-command="${command}"`));
  }

  assert.doesNotMatch(html, /id="actuator-table"/);
});

test('dashboard provides operator authorization controls', async () => {
  const html = await readFile(
    new URL('../frontend-web/index.html', import.meta.url),
    'utf8'
  );

  assert.match(html, /id="operator-token"/);
  assert.match(html, /type="password"/);
  assert.match(html, /id="clear-token"/);
});

test('actuator commands use the authorized SHOP-01 API', async () => {
  const js = await readFile(
    new URL('../frontend-web/scripts/actuators.js', import.meta.url),
    'utf8'
  );

  assert.ok(js.includes('/api/v1/actuators/SHOP-01/commands'));
  assert.ok(js.includes('Authorization'));
  assert.ok(js.includes('Bearer'));
  assert.ok(js.includes('command_event_id'));
  assert.ok(js.includes('reported_state'));

  assert.doesNotMatch(js, /localStorage|sessionStorage/);
  assert.doesNotMatch(js, /set_power/);
});

test('actuator controls include responsive mobile styling', async () => {
  const css = await readFile(
    new URL('../frontend-web/assets/styles/main.css', import.meta.url),
    'utf8'
  );

  assert.match(css, /\.shop-actuators/);
  assert.match(css, /\.operator-auth/);
  assert.match(css, /min-height:\s*44px/);
  assert.match(css, /@media\s*\(max-width:\s*500px\)/);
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

test('HTTP helper preserves service unavailable status', async () => {
  const {get} = await import('../frontend-web/scripts/http.js');
  const originalFetch = globalThis.fetch;

  try {
    globalThis.fetch = async () => ({
      ok: false,
      status: 503,
      json: async () => ({
        error: {
          message: 'Service temporarily unavailable.'
        }
      })
    });

    await assert.rejects(
      () => get('/telemetry/latest', {device_id: 'SHOP-01'}),
      error => {
        assert.equal(error.status, 503);
        assert.equal(error.message, 'Service temporarily unavailable.');
        return true;
      }
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test('dashboard handles telemetry read outages safely', async () => {
  const js = await readFile(
    new URL('../frontend-web/scripts/telemetry.js', import.meta.url),
    'utf8'
  );

  assert.match(js, /error\.status === 503/);
  assert.ok(js.includes('Reading unavailable.'));
  assert.ok(js.includes('Telemetry service temporarily unavailable (HTTP 503).'));
  assert.ok(js.includes('Event lookup temporarily unavailable (HTTP 503).'));
  assert.ok(js.includes('setInterval(refresh, REFRESH_MS)'));
});

test('frontend static assets require cache revalidation', async () => {
  const config = await readFile(
    new URL('../frontend-web/nginx.conf', import.meta.url),
    'utf8'
  );

  assert.match(
    config,
    /location\s+\/\s*\{[^}]*add_header\s+Cache-Control\s+"no-cache";/
  );
});