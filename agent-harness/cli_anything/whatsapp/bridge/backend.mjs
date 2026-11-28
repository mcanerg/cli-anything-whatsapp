import makeWASocket, {DisconnectReason, jidNormalizedUser} from '@whiskeysockets/baileys';

const silent = {level: 'silent', child() { return this; }, trace() {}, debug() {}, info() {}, warn() {}, error() {}, fatal() {}};
const terminalFailures = new Set([
  DisconnectReason.loggedOut, DisconnectReason.badSession, DisconnectReason.connectionReplaced,
  DisconnectReason.forbidden, DisconnectReason.multideviceMismatch,
]);

export function validate(request) {
  if (!['doctor', 'status', 'login', 'logout', 'send'].includes(request.operation)) {
    throw new Error('Unknown backend operation.');
  }
  if (request.operation === 'send') {
    if (!/^(self|\+[1-9]\d{6,14})$/.test(request.to ?? '')) throw new Error('Use self or an international phone number.');
    if (typeof request.text !== 'string' || !request.text.trim() || request.text.includes('\0') || Array.from(request.text).length > 16000) {
      throw new Error('Message text must contain 1–16000 characters.');
    }
    if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(request.requestId ?? '')) {
      throw new Error('A UUID request_id is required.');
    }
  }
}

export async function runOperation(store, request, {createSocket = makeWASocket, onQr = async () => {}} = {}) {
  validate(request);
  if (request.operation === 'doctor') return {ok: true, node: process.versions.node, backend: 'baileys', database: 'sqlite'};
  if (request.operation === 'send') {
    const previous = store.previous(request);
    if (previous) return previous;
  }
  if (request.operation === 'login' && store.meta('logged_out') === 'true') store.clearAuth();
  const auth = store.auth();
  if (request.operation !== 'login' && (!auth.creds.me?.id || store.meta('logged_out') === 'true')) {
    return {ok: true, connected: false, state: 'needs_login', account: null};
  }
  if (request.operation === 'login') store.write('creds', auth.creds);
  const timeoutMs = request.timeoutMs ?? (request.operation === 'login' ? 180000 : 45000);
  let socket;
  let settled = false;
  let executing = false;
  let restarts = 0;
  let beganSend = false;
  let qrWork = Promise.resolve();

  return await new Promise((resolve, reject) => {
    const finish = (result, error) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      socket?.end(undefined);
      qrWork.then(() => error ? reject(error) : resolve(result), reject);
    };
    const failed = error => {
      if (settled) return;
      if (beganSend) {
        finish(store.finish(request.requestId, 'unknown'));
      } else {
        finish(undefined, error);
      }
    };
    const timer = setTimeout(() => {
      if (beganSend) finish(store.finish(request.requestId, 'unknown'));
      else finish({ok: false, connected: false, state: 'timeout', error: 'WhatsApp connection timed out.'});
    }, timeoutMs);

    const connected = async current => {
      if (executing || settled || socket !== current) return;
      executing = true;
      try {
        const jid = jidNormalizedUser(auth.creds.me?.id ?? current.user?.id ?? '');
        const number = /^(\d{7,15})@s\.whatsapp\.net$/.exec(jid)?.[1];
        if (!number) throw new Error('WhatsApp account identity was unavailable.');
        store.write('creds', auth.creds);
        store.meta('logged_out', 'false');
        const status = {ok: true, connected: true, state: 'connected', account: `***${number.slice(-4)}`};
        if (request.operation === 'logout') {
          await current.logout();
          store.clearAuth();
          finish({ok: true, connected: false, state: 'logged_out'});
        } else if (request.operation === 'send') {
          const recipient = request.to === 'self' ? `+${number}` : request.to;
          store.begin(request, recipient);
          beganSend = true;
          const sent = await current.sendMessage(`${recipient.slice(1)}@s.whatsapp.net`, {text: request.text});
          if (settled) return;
          const id = sent?.key?.id;
          finish(store.finish(request.requestId, id ? 'submitted' : 'unknown', id ?? null));
        } else {
          finish(status);
        }
      } catch (error) {
        failed(error);
      }
    };

    const connect = () => {
      if (settled) return;
      try {
        const current = createSocket({auth, logger: silent, browser: ['CLI-Anything WhatsApp', 'Chrome', '2.0.0'],
          syncFullHistory: false, shouldSyncHistoryMessage: () => false, markOnlineOnConnect: false,
          emitOwnEvents: false, maxMsgRetryCount: 0, enableAutoSessionRecreation: false,
          enableRecentMessageCache: false, getMessage: async () => undefined,
          connectTimeoutMs: Math.min(timeoutMs, 30000), defaultQueryTimeoutMs: 30000,
          qrTimeout: 60000, shouldIgnoreJid: () => true});
        socket = current;
        current.ev.on('creds.update', update => {
          if (settled || socket !== current) return;
          try {
            Object.assign(auth.creds, update);
            store.write('creds', auth.creds);
          } catch (error) { failed(error); }
        });
        current.ev.on('connection.update', update => {
          if (settled || socket !== current) return;
          if (update.qr) {
            if (request.operation !== 'login') {
              finish({ok: true, connected: false, state: 'needs_login', account: null});
              return;
            }
            qrWork = qrWork.then(() => onQr(update.qr)).catch(failed);
          }
          if (update.connection === 'open') void connected(current);
          if (update.connection === 'close') {
            const code = update.lastDisconnect?.error?.output?.statusCode;
            if (request.operation === 'logout' && executing && code === DisconnectReason.loggedOut) {
              store.clearAuth();
              finish({ok: true, connected: false, state: 'logged_out'});
            } else if (beganSend) {
              finish(store.finish(request.requestId, 'unknown'));
            } else if (code === DisconnectReason.loggedOut) {
              store.meta('logged_out', 'true');
              finish({ok: true, connected: false, state: 'needs_login', account: null});
            } else if (terminalFailures.has(code) || restarts >= 3) {
              finish({ok: false, connected: false, state: 'connection_failed', code: code ?? null,
                error: 'WhatsApp connection failed. Run login if the linked device has been removed.'});
            } else {
              restarts += 1;
              executing = false;
              socket = undefined;
              current.end(undefined);
              connect();
            }
          }
        });
      } catch (error) { failed(error); }
    };
    connect();
  });
}
