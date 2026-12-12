const tokenInput = document.querySelector('#operator-token');
const clearToken = document.querySelector('#clear-token');
const errorBox = document.querySelector('#actuator-error');

const cards = new Map(
    [...document.querySelectorAll('[data-actuator]')].map(card => [
        card.dataset.actuator,
        card
    ])
);

const requests = new Set();
const latest = new Map();

let available = false;
let refreshing = false;

function setField(card, field, value) {
    card.querySelector(`[data-field="${field}"]`).textContent = value;
}

function updateButtons() {
    for (const [name, card] of cards) {
        const command = latest.get(name)?.command;

        card.querySelector('[data-command]').disabled =
            !available ||
            !tokenInput.value.trim() ||
            !latest.has(name) ||
            requests.has(name) ||
            command?.state === 'pending';
    }
}

function renderActuator(card, actuator) {
    const observed = actuator.observed;
    const report = observed?.report;
    const command = actuator.command;

    const freshness = observed?.state ?? 'unknown';

    setField(
        card,
        'observed',
        report
            ? `Reported state: ${report.reported_state} (${freshness})`
            : 'Reported state: Unknown'
    );

    setField(
        card,
        'report-id',
        report ? `Report event ID: ${report.event_id}` : ''
    );

    setField(
        card,
        'source-command-id',
        report
            ? `Source command ID: ${report.command_event_id ?? 'None'}`
            : ''
    );

    setField(
        card,
        'effect',
        report
            ? `Simulated effect: ${report.simulated_effect ?? 'Unknown'}`
            : ''
    );

    setField(
        card,
        'command',
        command
            ? `Latest command: ${command.command} (${command.state})`
            : 'Latest command: None'
    );

    setField(
        card,
        'command-id',
        command
            ? `Command event ID: ${command.command_event_id}`
            : ''
    );

    card.querySelector('[data-field="observed"]').className =
        freshness === 'fresh'
            ? 'actuator-fresh'
            : 'actuator-uncertain';
}

async function refreshActuators() {
   while (refreshing) {
    await new Promise(resolve => setTimeout(resolve, 100));
}

    refreshing = true;

    try {
        const response = await fetch('/api/v1/actuators', {
            cache: 'no-store',
signal: AbortSignal.timeout(5000),
        });

        if (!response.ok) {
            throw new Error('Unavailable');
        }

        const data = await response.json();

        latest.clear();

        for (const actuator of data.actuators) {
            if (actuator.device_id !== 'SHOP-01') continue;

            const card = cards.get(actuator.actuator);

            if (!card) continue;

            latest.set(actuator.actuator, actuator);
            renderActuator(card, actuator);
        }

        for (const [name, card] of cards) {
            if (!latest.has(name)) {
                renderActuator(card, {});
            }
        }

        available = true;
        errorBox.textContent = '';

    } catch {
        available = false;
        latest.clear();

        errorBox.textContent =
            'Actuator states are temporarily unavailable.';

        for (const card of cards.values()) {
            renderActuator(card, {});
        }

    } finally {
        refreshing = false;
        updateButtons();
    }
}

function commandError(status) {
    switch (status) {
        case 401:
            return 'Command refused: missing or invalid operator token.';
        case 403:
            return 'Command refused: operator permission required.';
        case 409:
            return 'Command conflict. Check the latest command state.';
        case 503:
            return 'Command service is temporarily unavailable.';
        default:
            return 'Command could not be accepted.';
    }
}

async function sendCommand(name, card, command) {
    const token = tokenInput.value.trim();

    if (!token) {
        setField(card, 'message', 'Operator token required.');
        return;
    }

    if (requests.has(name) || !available) return;

    requests.add(name);
    updateButtons();

    setField(card, 'message', 'Sending command...');

    try {
        const response = await fetch(
            '/api/v1/actuators/SHOP-01/commands',
            {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Authorization': `Bearer ${token}`
                },
                body: JSON.stringify({ command }),
signal: AbortSignal.timeout(5000)
            }
        );

        if (!response.ok) {
            setField(card, 'message', commandError(response.status));
            return;
        }

        const result = await response.json();

        setField(
            card,
            'message',
            `Command accepted: ${result.command_event_id}. ` +
            'Check the reported state for confirmation.'
        );

        await refreshActuators();

    } catch {
        setField(
            card,
            'message',
            'Command result unavailable. Check the reported state before retrying.'
        );

    } finally {
        requests.delete(name);
        updateButtons();
    }
}

for (const [name, card] of cards) {
    const button = card.querySelector('[data-command]');

    button.addEventListener('click', () => {
        sendCommand(name, card, button.dataset.command);
    });
}

tokenInput.addEventListener('input', updateButtons);

clearToken.addEventListener('click', () => {
    tokenInput.value = '';
    updateButtons();
});

updateButtons();
refreshActuators();

setInterval(() => {
    if (!refreshing) {
        refreshActuators();
    }
}, 2000);