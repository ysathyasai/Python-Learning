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

function fixture(replies) {
    const input = { value: '', focus() {} };
    const button = { disabled: false };
    const requests = [];
    const bubbles = [];
    let submit;
    const form = { addEventListener(event, listener) {
        assert.equal(event, 'submit');
        submit = listener;
    } };
    const elements = {
        'chat-form': form,
        'message-input': input,
        'send-message': button,
        messages: { appendChild(bubble) { bubbles.push(bubble); } },
        'mode-toggle': { setAttribute() {}, addEventListener() {} }
    };
    vm.runInNewContext(script, {
        document: {
            getElementById: id => elements[id],
            createElement: () => ({ children: [], append(...children) { this.children.push(...children); } }),
            body: { classList: { remove() {} } }
        },
        localStorage: { getItem: () => null },
        window: { addEventListener() {} },
        console: { error() {} },
        fetch(url, opts) {
            assert.equal(url, '/chat');
            requests.push(JSON.parse(opts.body).message);
            assert.ok(replies.length, 'unexpected send');
            return replies.shift()();
        }
    });
    return { input, button, requests, bubbles, submit: () => submit({ preventDefault() {} }) };
}

const response = reply => ({ ok: true, json: async () => ({ reply }) });

test('Slow chat preserves reply order and the next draft', async () => {
    let finish;
    const pending = new Promise(resolve => { finish = resolve; });
    const { input, button, requests, bubbles, submit } = fixture([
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
