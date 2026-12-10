const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { test } = require('node:test');
const vm = require('node:vm');

const html = fs.readFileSync(path.join(__dirname, 'templates', 'index.html'), 'utf8');
const scriptTag = '<script id="chatbot-client">';
const chunks = html.split(scriptTag);
assert.equal(chunks.length, 2, 'expected one inline chatbot script');
const closingTag = chunks[1].indexOf('</script>');
assert.ok(closingTag >= 0, 'missing chatbot script closing tag');
const script = chunks[1].slice(0, closingTag);

function fixture(replies, storage = { getItem: () => null, setItem() {} }) {
    const classes = new Set();
    const attributes = new Map();
    let toggleTheme;
    const input = { value: '', focus() {} };
    const button = { disabled: false };
    const requests = [];
    const timers = new Map();
    let timerId = 0;
    const bubbles = [];
    const scroller = {
        scrollTop: 0,
        scrollHeight: 300,
        clientHeight: 300,
        appendChild(bubble) {
            bubbles.push(bubble);
            this.scrollHeight += 60;
        }
    };
    let submit;
    const form = { addEventListener(event, listener) {
        assert.equal(event, 'submit');
        submit = listener;
    } };
    const elements = {
        'chat-form': form,
        'message-input': input,
        'send-message': button,
        messages: scroller,
        'mode-toggle': {
            setAttribute(name, value) { attributes.set(name, value); },
            addEventListener(event, listener) { assert.equal(event, 'click'); toggleTheme = listener; }
        }
    };
    const context = vm.createContext({
        document: {
            getElementById: id => elements[id],
            createElement: () => ({ children: [], append(...children) { this.children.push(...children); } }),
            body: { classList: {
                add: name => classes.add(name),
                remove: name => classes.delete(name),
                toggle(name) { return classes.has(name) ? (classes.delete(name), false) : (classes.add(name), true); }
            } }
        },
        localStorage: storage,
        window: { addEventListener() {} },
        console: { error() {} },
        AbortController,
        setTimeout(task, delay) {
            timers.set(++timerId, { task, delay });
            return timerId;
        },
        clearTimeout(id) { timers.delete(id); },
        fetch(url, opts) {
            assert.equal(url, '/chat');
            requests.push(JSON.parse(opts.body).message);
            assert.ok(replies.length, 'unexpected send');
            return replies.shift()(opts);
        }
    });
    vm.runInContext(script, context);
    return { input, button, requests, bubbles, timers, classes, attributes, toggleTheme, context, scroller, submit: () => submit({ preventDefault() {} }) };
}

const response = reply => ({ ok: true, json: async () => ({ reply }) });

test('Slow chat preserves reply order and the next draft', async () => {
    let finish;
    const pending = new Promise(resolve => { finish = resolve; });
    const { input, button, requests, bubbles, timers, submit } = fixture([
        () => pending, () => Promise.resolve(response('Second reply'))
    ]);
    input.value = 'First question';
    const first = submit();
    input.value = 'Second question';
    await submit();
    assert.deepEqual(requests, ['First question']);
    assert.equal(button.disabled, true);
    assert.equal(input.value, 'Second question');
    assert.equal(bubbles.length, 1);
    finish(response('First reply'));
    await first;
    assert.equal(button.disabled, false);
    assert.equal(input.value, 'Second question');
    assert.equal(timers.size, 0);
    await submit();
    assert.deepEqual(requests, ['First question', 'Second question']);
    assert.deepEqual(bubbles.map(b => b.className), ['message user', 'message bot', 'message user', 'message bot']);
    assert.equal(bubbles[1].children[0].textContent, 'First reply');
    assert.equal(bubbles[3].children[0].textContent, 'Second reply');
});

test('Chat send unlocks after HTTP or network failure', async () => {
    for (const failure of [() => Promise.resolve({ ok: false }), () => Promise.reject(Error('offline'))]) {
        const { input, button, requests, submit } = fixture([failure, () => Promise.resolve(response('Recovered'))]);
        input.value = 'Initial question';
        const sending = submit();
        assert.equal(button.disabled, true);
        input.value = 'My next draft';
        await sending;
        assert.equal(button.disabled, false);
        assert.equal(input.value, 'My next draft');
        assert.deepEqual(requests, ['Initial question']);
        await submit();
        assert.deepEqual(requests, ['Initial question', 'My next draft']);
    }
});

test('A stalled chat times out once and preserves the next draft', async () => {
    for (const stallAfterHeaders of [false, true]) {
        let signal;
        const slow = opts => {
            signal = opts.signal;
            const wait = new Promise((resolve, reject) => {
                signal?.addEventListener('abort', () => reject(signal.reason), { once: true });
            });
            return stallAfterHeaders ? Promise.resolve({ ok: true, json: () => wait }) : wait;
        };
        const { input, button, requests, bubbles, timers, submit } = fixture([
            slow, () => Promise.resolve(response('Next reply'))
        ]);
        input.value = 'Initial question';
        const first = submit();
        input.value = 'Unsent draft';
        assert.equal(button.disabled, true);
        assert.equal(timers.size, 1);
        const [{ task, delay }] = timers.values();
        assert.equal(delay, 10000);
        assert.equal(signal.aborted, false);
        task();
        await first;
        assert.equal(signal.aborted, true);
        assert.equal(button.disabled, false);
        assert.equal(timers.size, 0);
        assert.equal(input.value, 'Unsent draft');
        assert.deepEqual(requests, ['Initial question']);
        assert.match(bubbles[1].children[0].textContent, /timed out/i);
        await submit();
        assert.deepEqual(requests, ['Initial question', 'Unsent draft']);
        assert.match(bubbles[3].children[0].textContent, /Next reply/);
        assert.equal(timers.size, 0);
    }
});

test('Dark mode still changes when preference storage is blocked', async () => {
    const blocked = () => { throw new Error('Storage blocked'); };
    const { input, submit, classes, attributes, toggleTheme, bubbles } =
        fixture([() => Promise.resolve(response('Still here'))], { getItem: blocked, setItem: blocked });
    assert.equal(classes.has('dark'), false);
    assert.equal(attributes.get('aria-pressed'), 'false');
    toggleTheme();
    assert.equal(classes.has('dark'), true);
    assert.equal(attributes.get('aria-pressed'), 'true');
    toggleTheme();
    assert.equal(classes.has('dark'), false);
    assert.equal(attributes.get('aria-pressed'), 'false');
    input.value = 'Hello';
    await submit();
    assert.equal(bubbles[1].children[0].textContent, 'Still here');
});

test('Dark mode restores and updates a saved preference when available', () => {
    const values = new Map([['chat_dark_mode', '1']]);
    const { classes, attributes, toggleTheme } = fixture([], {
        getItem: key => values.get(key),
        setItem: (key, value) => values.set(key, value)
    });
    assert.equal(classes.has('dark'), true);
    assert.equal(attributes.get('aria-pressed'), 'true');
    toggleTheme();
    assert.equal(classes.has('dark'), false);
    assert.equal(values.get('chat_dark_mode'), '0');
});

test('A reply does not jump away from earlier messages', () => {
    const { context, scroller, bubbles } = fixture([]);
    for (let i = 0; i < 12; i++) context.appendMessage('Earlier note ' + i);
    scroller.scrollTop = 170;
    context.appendMessage('New reply');
    assert.equal(scroller.scrollTop, 170);
    assert.equal(bubbles.at(-1).children[0].textContent, 'New reply');

    scroller.scrollTop = scroller.scrollHeight - scroller.clientHeight - 10;
    context.appendMessage('Follow near the latest reply');
    assert.equal(scroller.scrollTop, scroller.scrollHeight);

    scroller.scrollTop = 170;
    context.appendMessage('User chooses to send a message', 'user');
    assert.equal(scroller.scrollTop, scroller.scrollHeight);
});
