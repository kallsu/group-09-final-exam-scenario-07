import {get} from './http.js';
import {escapeHtml as esc, timeMarkup} from './common.js';
import {productInfo} from './products.js';

const fields = [
  ['shelf_weight', 'Shelf weight'],
  ['customer_count', 'Customer count'],
  ['product_code', 'Product information']
];

const state = document.querySelector('#state');
const REFRESH_MS = 5000;
let refreshing = false;

function renderValue(reading) {
  if (reading.sensor_field !== 'product_code') {
    return `
      <p class="reading-value">
        ${esc(reading.value ?? 'Unknown')}
        ${esc(reading.unit)}
      </p>
    `;
  }

  const product = productInfo(reading.value);

  return `
    <p class="reading-value">${esc(reading.value ?? 'Unknown')}</p>
    <p>${product
      ? `<strong>${esc(product.name)}</strong><br>${esc(product.description)}`
      : 'No product information for this code.'}</p>
  `;
}

// Leave unchanged content alone, so polling does not clear a text selection
// or make a screen reader repeat itself.
function setIfChanged(element, property, value) {
  if (element.dataset.shown !== value) {
    element[property] = value;
    element.dataset.shown = value;
  }
}

function renderReading(reading) {
  if (!reading) {
    return '<p class="empty">No reading available.</p>';
  }

  let statusClass = 'unknown';

  if (reading.low_stock === true || reading.full === true) {
    statusClass = 'true';
  } else if (reading.status === 'normal') {
    statusClass = 'false';
  }

  return `
    ${renderValue(reading)}
    <p class="status ${statusClass}">
      ${esc(reading.status ?? 'Unknown')}
    </p>
    <dl class="reading-details">
      <dt>Device</dt>
      <dd>${esc(reading.device_id)}</dd>
      <dt>Event ID</dt>
      <dd>${esc(reading.event_id)}</dd>
      <dt>Observed at</dt>
      <dd>${timeMarkup(reading.timestamp)}</dd>
    </dl>
  `;
}

async function refresh() {
  if (refreshing) return;
  refreshing = true;

  try {
    const data = await get('/telemetry/latest', {
      device_id: 'SHOP-01'
    });

    for (const [field] of fields) {
      const reading = data.items.find(
        item => item.sensor_field === field
      );

      setIfChanged(
        document.querySelector(`#${field}`),
        'innerHTML',
        renderReading(reading)
      );
    }

    setIfChanged(state, 'textContent', data.items.length
      ? 'Showing latest stored SHOP-01 readings, updated every 5 seconds.'
      : 'No SHOP-01 readings available.');
  } catch (error) {
    for (const [field] of fields) {
      setIfChanged(
        document.querySelector(`#${field}`),
        'textContent',
        'Reading unavailable.'
      );
    }

    setIfChanged(
      state,
      'textContent',
      error.status === 503
        ? 'Telemetry service temporarily unavailable (HTTP 503). Retrying automatically.'
        : 'Unable to load telemetry. Trying again every 5 seconds.'
    );
  } finally {
    refreshing = false;
  }
}

async function searchEvent(event) {
  event.preventDefault();

  const eventId = document.querySelector('#event-id').value.trim();
  const result = document.querySelector('#event-result');

  if (!/^[A-Za-z0-9-]{1,64}$/.test(eventId)) {
    result.textContent = 'Enter a valid event ID.';
    return;
  }

  result.textContent = 'Searching...';

  try {
    const data = await get('/telemetry', {
      device_id: 'SHOP-01',
      event_id: eventId
    });

    if (!data.items.length) {
      result.textContent = 'No matching event found.';
      return;
    }

    result.innerHTML = data.items.map(reading => `
      <article>
        <h3>${esc(reading.sensor_field)}</h3>
        ${renderReading(reading)}
      </article>
    `).join('');
  } catch (error) {
    result.textContent = error.status === 503
      ? 'Event lookup temporarily unavailable (HTTP 503). Please retry after service recovery.'
      : 'Unable to retrieve the event. Please try again.';
  }
}

document.querySelector('#controls').addEventListener('submit', event => {
  event.preventDefault();
  refresh();
});

document.querySelector('#event-search').addEventListener(
  'submit', searchEvent
);

refresh();
setInterval(refresh, REFRESH_MS);