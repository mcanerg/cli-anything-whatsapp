import {DatabaseSync} from 'node:sqlite';
import {createHash} from 'node:crypto';
import {chmodSync, mkdirSync} from 'node:fs';
import {dirname} from 'node:path';
import {BufferJSON, initAuthCreds, proto} from '@whiskeysockets/baileys';

export class Store {
  constructor(path) {
    mkdirSync(dirname(path), {recursive: true, mode: 0o700});
    this.db = new DatabaseSync(path);
    chmodSync(path, 0o600);
    this.db.exec(`
      PRAGMA busy_timeout=5000;
      PRAGMA journal_mode=WAL;
      PRAGMA synchronous=FULL;
      CREATE TABLE IF NOT EXISTS auth (name TEXT PRIMARY KEY, value TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS metadata (name TEXT PRIMARY KEY, value TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS sends (
        request_id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, recipient TEXT NOT NULL,
        state TEXT NOT NULL, message_id TEXT, updated_at TEXT NOT NULL
      );
      UPDATE sends SET state='unknown' WHERE state='sending';
    `);
  }

  read(name) {
    const row = this.db.prepare('SELECT value FROM auth WHERE name=?').get(name);
    return row ? JSON.parse(row.value, BufferJSON.reviver) : undefined;
  }

  write(name, value) {
    if (value === null || value === undefined) {
      this.db.prepare('DELETE FROM auth WHERE name=?').run(name);
    } else {
      this.db.prepare('INSERT OR REPLACE INTO auth(name,value) VALUES(?,?)')
        .run(name, JSON.stringify(value, BufferJSON.replacer));
    }
  }

  meta(name, value) {
    if (value !== undefined) {
      this.db.prepare('INSERT OR REPLACE INTO metadata(name,value) VALUES(?,?)').run(name, String(value));
    }
    return this.db.prepare('SELECT value FROM metadata WHERE name=?').get(name)?.value;
  }

  clearAuth() {
    this.db.exec('BEGIN IMMEDIATE');
    try {
      this.db.exec('DELETE FROM auth; DELETE FROM metadata; COMMIT;');
    } catch (error) {
      this.db.exec('ROLLBACK');
      throw error;
    }
  }

  auth() {
    const creds = this.read('creds') ?? initAuthCreds();
    const keys = {
      get: async (type, ids) => {
        const result = Object.create(null);
        for (const id of ids) {
          let value = this.read(`${type}:${id}`);
          if (type === 'app-state-sync-key' && value) {
            value = proto.Message.AppStateSyncKeyData.fromObject(value);
          }
          result[id] = value;
        }
        return result;
      },
      set: async data => {
        this.db.exec('BEGIN IMMEDIATE');
        try {
          for (const [type, entries] of Object.entries(data)) {
            for (const [id, value] of Object.entries(entries ?? {})) this.write(`${type}:${id}`, value);
          }
          this.db.exec('COMMIT');
        } catch (error) {
          this.db.exec('ROLLBACK');
          throw error;
        }
      },
    };
    return {creds, keys};
  }

  previous(request) {
    const row = this.db.prepare('SELECT * FROM sends WHERE request_id=?').get(request.requestId);
    if (!row) return null;
    if (row.fingerprint !== this.fingerprint(request)) {
      throw new Error('request_id already belongs to different message content or recipient.');
    }
    return this.receipt(row);
  }

  fingerprint(request) {
    return createHash('sha256').update(JSON.stringify([request.to, request.text])).digest('hex');
  }

  begin(request, recipient) {
    this.db.prepare(`INSERT INTO sends(request_id,fingerprint,recipient,state,updated_at)
      VALUES(?,?,?,'sending',?)`).run(request.requestId, this.fingerprint(request), recipient, new Date().toISOString());
  }

  finish(requestId, state, messageId = null) {
    this.db.prepare('UPDATE sends SET state=?,message_id=?,updated_at=? WHERE request_id=?')
      .run(state, messageId, new Date().toISOString(), requestId);
    return this.receipt(this.db.prepare('SELECT * FROM sends WHERE request_id=?').get(requestId));
  }

  receipt(row) {
    return {requestId: row.request_id, recipient: row.recipient, state: row.state,
      messageId: row.message_id ?? null};
  }

  close() {
    this.db.close();
  }
}
