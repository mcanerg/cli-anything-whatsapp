# WhatsApp harness architecture

## Public entry points

The Python Click command owns draft editing, REPL interaction, process timeouts and human/JSON output. The bundled Node bridge owns the WhatsApp protocol, authentication and durable submission receipts. Baileys implements the linked-device protocol.

## Storage and connection lifecycle

Python uses platform-specific application data/cache paths and cross-platform file locks. Each online operation holds the profile lock while one Node process uses the profile's SQLite database. Credentials and Signal keys use Baileys BufferJSON serialization. SQLite transactions protect key batches, and FULL synchronous mode protects the send ledger.

Each submission validates an exact self/phone target, records a content fingerprint with its UUID, persists a sending record, invokes Baileys, and persists a submitted or unknown receipt. A later process converts orphaned sending records to unknown before looking up the same UUID. It returns a recorded receipt before creating another socket. This bounds retries after interruption without asserting delivery.

## Command map

- `setup` resolves the pinned runtime from the packaged npm lockfile.
- `doctor` imports the protocol library and checks a real local SQLite store.
- `login`, `status` and `logout` manage a linked-device account.
- `draft`, `save`, `undo` and `redo` manage local draft state.
- `prepare` invokes a desktop URI handler with a validated official WhatsApp URL.
- `send --confirm-send` submits one text message through the linked-device account.

## Compatibility

The Python package uses the PEP 420 `cli_anything` namespace. CLI command names and version 1 phone/self draft fields remain readable. A submitted legacy receipt is returned directly. An ambiguous legacy request retains its identity and requires manual result checking across backends. The version 2 status response describes the standalone connection.

## Observable output

Text drafts and receipts provide inspectable state. The real protocol library handles submission. A login QR PNG is encoded by node-qrcode. Local automated tests verify the real SQLite files and real backend imports, while injected sockets exercise repeat/failure cases. Live account checks are reported explicitly in TEST.md.
