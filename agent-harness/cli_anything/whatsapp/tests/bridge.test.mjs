import assert from 'node:assert/strict';
import {test} from 'node:test';
import {EventEmitter} from 'node:events';
import {mkdtempSync, rmSync, readFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {randomUUID} from 'node:crypto';
import {setTimeout as delay} from 'node:timers/promises';
const DisconnectReason = {loggedOut: 401, restartRequired: 515};
import {Store} from '../bridge/store.mjs';
import {runOperation} from '../bridge/backend.mjs';

function fixture(t, authenticated = true) {
  const directory = mkdtempSync(join(tmpdir(), 'whatsapp-bridge-'));
  const path = join(directory, 'session.sqlite3');
  let store = new Store(path);
  if (authenticated) {
    const auth = store.auth();
    auth.creds.registered = true;
    auth.creds.me = {id: '15555550100@s.whatsapp.net'};
    store.write('creds', auth.creds);
  }
  t.after(() => { try { store.close(); } catch {} rmSync(directory, {recursive: true, force: true}); });
  return {get store() {return store;}, path, reopen() {store.close(); store = new Store(path); return store;}};
}

function socketFactory({send = async () => ({key: {id: 'accepted-fixture-id'}}), connect} = {}) {
  const calls = {connections: 0, sends: [], ended: 0};
  const createSocket = configuration => {
    calls.connections += 1;
    const socket = {ev: new EventEmitter(), user: configuration.auth.creds.me,
      end() {calls.ended += 1;},
      async sendMessage(jid, content) {calls.sends.push({jid, content}); return send(socket);},
      async logout() {socket.ev.emit('connection.update', {connection: 'close', lastDisconnect: {error: {output: {statusCode: DisconnectReason.loggedOut}}}});},
    };
    queueMicrotask(() => connect ? connect(socket, configuration, calls) : socket.ev.emit('connection.update', {connection: 'open'}));
    return socket;
  };
  return {calls, createSocket};
}

const message = () => ({operation: 'send', to: 'self', text: 'Fixture message', requestId: randomUUID()});

test('doctor imports real Baileys and creates an actual SQLite database', async t => {
  const f = fixture(t, false);
  const result = await runOperation(f.store, {operation: 'doctor'});
  assert.equal(result.backend, 'baileys');
  assert.equal(readFileSync(f.path).subarray(0, 16).toString(), 'SQLite format 3\0');
});

test('unpaired status returns needs_login without opening a socket', async t => {
  const f = fixture(t, false);
  const result = await runOperation(f.store, {operation: 'status'}, {createSocket() {throw new Error('unexpected socket');}});
  assert.equal(result.state, 'needs_login');
});

test('credentials and signal keys survive a new Store instance', async t => {
  const f = fixture(t);
  await f.store.auth().keys.set({'session': {'fixture': Buffer.from('signal fixture')}});
  f.reopen();
  assert.equal(f.store.auth().creds.registered, true);
  assert.deepEqual((await f.store.auth().keys.get('session', ['fixture'])).fixture, Buffer.from('signal fixture'));
});

test('a submitted request is replayed without another socket or send', async t => {
  const f = fixture(t);
  const fake = socketFactory();
  const request = message();
  const first = await runOperation(f.store, request, fake);
  f.reopen();
  const second = await runOperation(f.store, request, fake);
  assert.deepEqual(second, first);
  assert.equal(first.state, 'submitted');
  assert.equal(fake.calls.connections, 1);
  assert.equal(fake.calls.sends.length, 1);
  assert.equal(fake.calls.sends[0].jid, '15555550100@s.whatsapp.net');
});

test('exact phone recipients are used without lookup or substitution', async t => {
  const f = fixture(t);
  const fake = socketFactory();
  await runOperation(f.store, {...message(), to: '+15555550199'}, fake);
  assert.equal(fake.calls.sends[0].jid, '15555550199@s.whatsapp.net');
});

test('a request ID with conflicting content fails before network access', async t => {
  const f = fixture(t);
  const fake = socketFactory();
  const request = message();
  await runOperation(f.store, request, fake);
  await assert.rejects(runOperation(f.store, {...request, text: 'different'}, fake), /different message/);
  assert.equal(fake.calls.sends.length, 1);
});

test('an uncertain send is recorded and never automatically submitted again', async t => {
  const f = fixture(t);
  const fake = socketFactory({send: async () => {throw new Error('fixture disconnect');}});
  const request = message();
  assert.equal((await runOperation(f.store, request, fake)).state, 'unknown');
  f.reopen();
  assert.equal((await runOperation(f.store, request, fake)).state, 'unknown');
  assert.equal(fake.calls.sends.length, 1);
});

test('a crashed in-flight request recovers as unknown', async t => {
  const f = fixture(t);
  const request = message();
  f.store.begin(request, '+15555550100');
  f.reopen();
  const fake = socketFactory();
  assert.equal((await runOperation(f.store, request, fake)).state, 'unknown');
  assert.equal(fake.calls.connections, 0);
});

test('re-pairing restart uses the updated persistent credentials', async t => {
  const f = fixture(t, false);
  const fake = socketFactory({connect(socket, configuration, calls) {
    if (calls.connections === 1) {
      socket.ev.emit('creds.update', {registered: true, me: {id: '15555550100@s.whatsapp.net'}});
      socket.ev.emit('connection.update', {connection: 'close', lastDisconnect: {error: {output: {statusCode: DisconnectReason.restartRequired}}}});
    } else {
      socket.ev.emit('connection.update', {connection: 'open'});
    }
  }});
  assert.equal((await runOperation(f.store, {operation: 'login'}, fake)).connected, true);
  f.reopen();
  assert.equal((await runOperation(f.store, {operation: 'status'}, socketFactory())).connected, true);
});

test('logout preserves send receipts and removes authentication', async t => {
  const f = fixture(t);
  const request = message();
  await runOperation(f.store, request, socketFactory());
  assert.equal((await runOperation(f.store, {operation: 'logout'}, socketFactory())).state, 'logged_out');
  assert.equal(f.store.read('creds'), undefined);
  assert.equal(f.store.previous(request).state, 'submitted');
});

test('QR events from a status check request login without publishing a QR', async t => {
  const f = fixture(t);
  let exposed = false;
  const fake = socketFactory({connect(socket) {socket.ev.emit('connection.update', {qr: 'fixture-only'});}});
  const result = await runOperation(f.store, {operation: 'status'}, {...fake, onQr: async () => {exposed = true;}});
  assert.equal(result.state, 'needs_login');
  assert.equal(exposed, false);
});

test('timeout during send remains unknown even when a late rejection arrives', async t => {
  const f = fixture(t);
  const fake = socketFactory({send: async () => {await delay(30); throw new Error('late fixture error');}});
  const result = await runOperation(f.store, {...message(), timeoutMs: 5}, fake);
  assert.equal(result.state, 'unknown');
  await delay(40);
});

test('invalid input fails before connection creation', async t => {
  const f = fixture(t);
  const fake = socketFactory();
  for (const input of [{...message(), to: 'guess'}, {...message(), text: ' '}, {...message(), requestId: 'bad'}]) {
    await assert.rejects(runOperation(f.store, input, fake));
  }
  assert.equal(fake.calls.connections, 0);
});


test('a QR-linked account can reconnect when the optional registered flag stays false', async t => {
  const f = fixture(t);
  const creds = f.store.read('creds');
  creds.registered = false;
  f.store.write('creds', creds);
  f.reopen();
  const result = await runOperation(f.store, {operation: 'status'}, socketFactory());
  assert.equal(result.connected, true);
});


test('Unicode message limits count code points consistently with Python drafts', async t => {
  const f = fixture(t);
  const fake = socketFactory();
  assert.equal((await runOperation(f.store, {...message(), text: '😀'.repeat(8001)}, fake)).state, 'submitted');
  await assert.rejects(runOperation(f.store, {...message(), text: '😀'.repeat(16001)}, fake));
  assert.equal(fake.calls.sends.length, 1);
});
