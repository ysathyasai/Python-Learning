const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { test } = require('node:test');
const vm = require('node:vm');

const html = fs.readFileSync(path.join(__dirname, 'templates', 'index.html'), 'utf8');
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
const blank = Array(9).fill('');

function element(classes = []) {
    const stored = new Set(classes);
    return {
        textContent: '',
        attributes: new Map(),
        setAttribute(name, value) { this.attributes.set(name, String(value)); },
        className: '',
        addEventListener() {},
        classList: {
            add(name) { stored.add(name); },
            remove(name) { stored.delete(name); },
            contains(name) { return stored.has(name); }
        }
    };
}

function fixture(responses) {
    const calls = [];
    const cells = blank.map(() => element());
    const symbols = [element(), element()];
    symbols.forEach(button => button.disabled = false);
    const selection = element(['active']);
    const loading = element();
    const outcome = element();
    const turn = element();
    const body = element();
    const document = {
        body, activeElement: body,
        querySelector: key => ({ '.symbol-selection': selection, '.loading': loading })[key],
        querySelectorAll: key => key === '.symbol-selection button' ? symbols : cells,
        getElementById: key => ({ status: outcome, 'turn-info': turn })[key]
    };
    [...cells, ...symbols].forEach(control => {
        control.focus = () => {
            if (!control.disabled) document.activeElement = control;
        };
    });
    const context = vm.createContext({
        document, console,
        fetch(url) {
            calls.push(url);
            const next = responses.shift();
            assert.ok(next, 'unexpected request ' + url);
            assert.equal(url, next.url);
            return Promise.resolve(next.reply).then(response => ({ ok: true, ...response }));
        }
    });
    vm.runInContext(script, context);
    return { calls, cells, symbols, selection, loading, outcome, turn, context, document };
}

function delayed(url) {
    let resolve;
    let started;
    const ready = new Promise(done => { started = done; });
    const response = new Promise(done => { resolve = done; });
    return { url, get reply() { started(); return response; }, ready,
        complete(data) { resolve({ json: async () => data }); } };
}

const symbolSuccess = () => ({ url: '/set-symbol', reply: { json: async () => ({ success: true }) } });

test('New Game ignores a late symbol selection', async () => {
    const pending = delayed('/set-symbol');
    const { context, selection, turn } = fixture([pending]);
    const oldGame = context.selectSymbol('X');
    await pending.ready;
    context.resetGame();
    pending.complete({ success: true });
    await oldGame;
    assert.equal(selection.classList.contains('active'), true);
    assert.equal(turn.textContent, 'Choose your symbol to start');
});

test('New Game clears and keeps the board clear after a late move', async () => {
    const pending = delayed('/make-move');
    const { context, cells, loading, outcome, turn } = fixture([symbolSuccess(), pending]);
    await context.selectSymbol('X');
    const oldMove = context.handleCellClick(0);
    await pending.ready;
    outcome.textContent = 'Old status';
    context.resetGame();
    pending.complete({ board: ['X', ...blank.slice(1)], gameOver: false, currentPlayer: 'X' });
    await oldMove;
    assert.deepEqual(cells.map(cell => cell.textContent), blank);
    assert.equal(loading.classList.contains('active'), false);
    assert.equal(outcome.textContent, '');
    assert.equal(turn.textContent, 'Choose your symbol to start');
});

test('A late AI opener cannot overwrite the next game', async () => {
    const pending = delayed('/make-move');
    const { context, cells, selection, turn } = fixture([symbolSuccess(), pending, symbolSuccess()]);
    const oldGame = context.selectSymbol('O');
    await pending.ready;
    context.resetGame();
    await context.selectSymbol('X');
    pending.complete({ board: ['X', ...blank.slice(1)], gameOver: false, currentPlayer: 'O' });
    await oldGame;
    assert.deepEqual(cells.map(cell => cell.textContent), blank);
    assert.equal(selection.classList.contains('active'), false);
    assert.equal(turn.textContent, 'Current turn: X');
});

test('One move request is sent while a turn is pending', async () => {
    const pending = delayed('/make-move');
    const first = ['X', 'O', ...blank.slice(2)];
    const next = [...first.slice(0, 2), 'X', 'O', ...blank.slice(4)];
    const second = { url: '/make-move',
        reply: { json: async () => ({ board: next, gameOver: false, currentPlayer: 'X' }) } };
    const { context, cells, calls, loading } = fixture([symbolSuccess(), pending, second]);
    await context.selectSymbol('X');
    const active = context.handleCellClick(0);
    await pending.ready;
    await context.handleCellClick(2);
    assert.equal(calls.filter(url => url === '/make-move').length, 1);
    assert.equal(loading.classList.contains('active'), true);
    pending.complete({ board: first, gameOver: false, currentPlayer: 'X' });
    await active;
    assert.deepEqual(cells.map(cell => cell.textContent), first);
    assert.equal(loading.classList.contains('active'), false);

    await context.handleCellClick(2);
    assert.equal(calls.filter(url => url === '/make-move').length, 2);
    assert.deepEqual(cells.map(cell => cell.textContent), next);
});

test('A failed start restores symbol choice and clears the spinner', async () => {
    const failure = { url: '/make-move', reply: { ok: false, json: async () => ({ error: 'Unavailable' }) } };
    const { context, selection, loading, outcome, turn } = fixture([symbolSuccess(), failure, symbolSuccess()]);
    await context.selectSymbol('O');
    assert.equal(selection.classList.contains('active'), true);
    assert.equal(loading.classList.contains('active'), false);
    assert.match(outcome.textContent, /choose a symbol again/i);
    assert.equal(turn.textContent, 'Choose your symbol to start');
    await context.selectSymbol('X');
    assert.equal(selection.classList.contains('active'), false);
    assert.equal(outcome.textContent, '');
});

test('A failed move clears loading and permits a retry', async () => {
    const failure = { url: '/make-move', get reply() { return Promise.reject(new Error('Offline')); } };
    const next = ['X', 'O', ...blank.slice(2)];
    const success = { url: '/make-move', reply: { json: async () => ({ board: next, gameOver: false, currentPlayer: 'X' }) } };
    const { context, cells, loading, outcome } = fixture([symbolSuccess(), failure, success]);
    await context.selectSymbol('X');
    await context.handleCellClick(0);
    assert.equal(loading.classList.contains('active'), false);
    assert.equal(outcome.className, 'status error');
    assert.match(outcome.textContent, /try again or choose new game/i);
    assert.deepEqual(cells.map(cell => cell.textContent), blank);
    await context.handleCellClick(0);
    assert.equal(outcome.textContent, '');
    assert.deepEqual(cells.map(cell => cell.textContent), next);
});

test('An old failure cannot interrupt the new game', async () => {
    const pending = delayed('/set-symbol');
    const { context, selection, outcome, turn } = fixture([pending, symbolSuccess()]);
    const old = context.selectSymbol('O');
    await pending.ready;
    context.resetGame();
    await context.selectSymbol('X');
    pending.complete({ error: 'Old error' });
    await old;
    assert.equal(selection.classList.contains('active'), false);
    assert.equal(outcome.textContent, '');
    assert.equal(turn.textContent, 'Current turn: X');
});

test('Only one symbol selection is pending through the AI opener', async () => {
    const start = delayed('/set-symbol');
    const opener = delayed('/make-move');
    const { context, calls, cells, symbols, turn } = fixture([start, opener]);
    const first = context.selectSymbol('O');
    await start.ready;
    const beforeOpener = context.selectSymbol('X');
    assert.equal(calls.filter(url => url === '/set-symbol').length, 1);
    assert.ok(symbols.every(button => button.disabled));
    start.complete({ success: true });
    await opener.ready;
    const whileOpening = context.selectSymbol('X');
    assert.equal(calls.filter(url => url === '/set-symbol').length, 1);
    assert.ok(symbols.every(button => button.disabled));
    opener.complete({ board: ['X', ...blank.slice(1)], gameOver: false, currentPlayer: 'O' });
    await Promise.all([first, beforeOpener, whileOpening]);
    assert.deepEqual(calls, ['/set-symbol', '/make-move']);
    assert.equal(cells[0].textContent, 'X');
    assert.equal(turn.textContent, 'Current turn: O');
    assert.ok(symbols.every(button => !button.disabled));
});

test('Board labels describe every square before play', () => {
    const group = html.match(/<div[^>]*id="board"[^>]*>/)[0];
    assert.match(group, /role="group"/);
    assert.match(group, /aria-label="Tic-Tac-Toe board"/);
    const tags = [...html.matchAll(/<button class="cell" data-index="(\d+)"[^>]*>/g)];
    assert.equal(tags.length, 9);
    tags.forEach(([tag, index], i) => {
        assert.equal(Number(index), i);
        const label = `Row ${Math.floor(i / 3) + 1}, column ${i % 3 + 1}: empty`;
        assert.ok(tag.includes(`aria-label="${label}"`), tag);
    });
});

test('Board labels follow played marks and reset', async () => {
    const next = ['X', 'O', ...blank.slice(2)];
    const move = { url: '/make-move', reply: { json: async () => ({ board: next, gameOver: false, currentPlayer: 'X' }) } };
    const { context, cells } = fixture([symbolSuccess(), move]);
    await context.selectSymbol('X');
    await context.handleCellClick(0);
    assert.equal(cells[0].attributes.get('aria-label'), 'Row 1, column 1: X');
    assert.equal(cells[1].attributes.get('aria-label'), 'Row 1, column 2: O');
    assert.equal(cells[8].attributes.get('aria-label'), 'Row 3, column 3: empty');
    context.resetGame();
    cells.forEach((cell, i) => {
        const label = `Row ${Math.floor(i / 3) + 1}, column ${i % 3 + 1}: empty`;
        assert.equal(cell.attributes.get('aria-label'), label);
    });
});

test('Focus follows the first open square and returns to symbol choice', async () => {
    for (const symbol of ['X', 'O']) {
        const started = { url: '/make-move',
            reply: { json: async () => ({ board: ['X', ...blank.slice(1)], gameOver: false, currentPlayer: 'O' }) } };
        const { context, symbols, cells, document } = fixture(
            symbol === 'X' ? [symbolSuccess()] : [symbolSuccess(), started]
        );
        symbols[symbol === 'X' ? 0 : 1].focus();
        await context.selectSymbol(symbol);
        assert.equal(document.activeElement, cells[symbol === 'X' ? 0 : 1]);
        context.resetGame();
        assert.equal(document.activeElement, symbols[0]);
    }
});

test('Pending and stale choices respect where focus moved', async () => {
    const pending = delayed('/set-symbol');
    const { context, symbols, document } = fixture([pending]);
    symbols[0].focus();
    const started = context.selectSymbol('X');
    await pending.ready;
    const outside = element();
    document.activeElement = outside;
    pending.complete({ success: true });
    await started;
    assert.equal(document.activeElement, outside);

    const old = delayed('/set-symbol');
    const next = fixture([old, symbolSuccess()]);
    next.symbols[0].focus();
    const outdated = next.context.selectSymbol('X');
    await old.ready;
    next.context.resetGame();
    await next.context.selectSymbol('X');
    next.cells[4].focus();
    old.complete({ success: true });
    await outdated;
    assert.equal(next.document.activeElement, next.cells[4]);
});
