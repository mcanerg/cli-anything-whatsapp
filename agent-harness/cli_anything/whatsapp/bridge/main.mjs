import {writeFile, rename, chmod} from 'node:fs/promises';
import {resolve} from 'node:path';
import {randomUUID} from 'node:crypto';
import {Store} from './store.mjs';
import {runOperation} from './backend.mjs';
import QRCode from 'qrcode';

process.umask(0o077);
const emit = value => process.stdout.write(JSON.stringify(value) + '\n');
let store;
try {
  let input = '';
  for await (const chunk of process.stdin) {
    input += chunk;
    if (Buffer.byteLength(input) > 100000) throw new Error('Request exceeded the input limit.');
  }
  const request = JSON.parse(input);
  if (typeof request.database !== 'string') throw new Error('A database path is required.');
  store = new Store(resolve(request.database));
  const result = await runOperation(store, request, {onQr: async qr => {
    if (request.qrFile) {
      const path = resolve(request.qrFile);
      const temporary = path + '.' + randomUUID() + '.tmp';
      const png = await QRCode.toBuffer(qr, {width: 512, margin: 4, errorCorrectionLevel: 'M'});
      await writeFile(temporary, png, {mode: 0o600, flag: 'wx'});
      await rename(temporary, path);
      await chmod(path, 0o600);
    }
    const terminal = await QRCode.toString(qr, {type: 'terminal', small: true});
    emit({event: 'qr', terminal, qrFile: request.qrFile ?? null});
  }});
  emit({result});
} catch (error) {
  // Library exception messages can contain private protocol material.
  const safe = /^(request_id already|Use self|Message text|A UUID|Unknown backend|A database|Request exceeded)/.test(error.message ?? '');
  emit({result: {ok: false, state: 'error', error: safe ? error.message : 'WhatsApp backend failed. Check setup and connection status.'}});
  process.exitCode = 1;
} finally {
  store?.close();
}
