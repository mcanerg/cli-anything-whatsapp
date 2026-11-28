# CLI-Anything WhatsApp

A standalone WhatsApp linked-device CLI for scripts and AI agents. It provides QR login, persistent credentials, text drafts, JSON output and durable send receipts. The Python command launches a bundled Node.js bridge using Baileys.

## Install

Use Python 3.10 or newer and Node.js 24 or newer with npm. Node.js LTS installers are available from [nodejs.org](https://nodejs.org/en/download).

Install the published release with pipx.

```sh
pipx install https://github.com/mcanerg/cli-anything-whatsapp/releases/download/v2.0.0/cli_anything_whatsapp-2.0.0-py3-none-any.whl
```

From the downloaded or cloned repository directory, `pipx install ./agent-harness` also installs the CLI. Then initialize the backend and pair your account.

```sh
cli-anything-whatsapp setup
cli-anything-whatsapp --json doctor
cli-anything-whatsapp login
cli-anything-whatsapp --json status
```

`setup` installs the exact npm dependency versions recorded in the bundled lockfile. `doctor` loads the real backend and checks SQLite locally. In `login`, scan the terminal QR from WhatsApp on your phone through **Settings → Linked devices → Link a device**. A refreshing PNG can also be written with `login --qr-file ./whatsapp-login.png`.

A virtual environment is another supported installation path.

```sh
python -m venv .venv
```

Activate it with `. .venv/bin/activate` on macOS/Linux or `.venv\Scripts\Activate.ps1` in Windows PowerShell, then run `python -m pip install ./agent-harness` and the same setup/login commands above.

## Send a message

Create a draft for your own chat, inspect it, then submit it explicitly.

```sh
cli-anything-whatsapp --draft ./message.json draft new --self --text "Hello from the CLI"
cli-anything-whatsapp --json --draft ./message.json draft show
cli-anything-whatsapp --json --draft ./message.json --dry-run send --confirm-send
cli-anything-whatsapp --json --draft ./message.json send --confirm-send
```

For another recipient, use `--phone` with an exact international number. The number below is a documentation fixture.

```sh
cli-anything-whatsapp --draft ./message.json draft new --phone +15555550100 --text "Hello"
cli-anything-whatsapp --json --draft ./message.json send --confirm-send
```

The optional `--name` field labels a draft. Recipient selection uses the supplied phone number. Sending uses the linked account directly. A desktop WhatsApp URI handler is used by `prepare` for opening a prefilled phone chat.

## Send receipts

The CLI saves a UUID `request_id` in the draft before contacting the backend. The backend saves a matching record in SQLite before attempting submission. Repeat the same command with the same draft to read the recorded result.

- `submitted` and a `messageId` record WhatsApp's acceptance of the message.
- `unknown` records an attempt whose outcome could not be confirmed. Inspect WhatsApp before deciding whether another message is needed.
- Reusing a request ID for different content or a different recipient fails.
- An in-flight record left by a terminated process becomes `unknown` on the next command.

These receipts describe submission. Recipient delivery and read status require separate evidence. Editing a draft with an unresolved send is blocked. Explicitly creating a new draft creates a new message intent. Historical receipts are retained when logging out of a profile.

## Command reference

| Command | Purpose |
| --- | --- |
| `setup` | Install locked Node dependencies |
| `doctor` | Load Baileys and check SQLite locally |
| `login [--qr-file PATH]` | Pair a linked device and save credentials |
| `status` | Probe the account connection |
| `status --offline` | Inspect local state and runtime presence |
| `logout --confirm-logout` | Revoke this profile's linked device |
| `draft new` | Create a phone or self-chat draft |
| `draft set-recipient` | Set the draft's recipient |
| `draft set-text` | Edit the message text |
| `draft show` | Display the current draft |
| `prepare` | Open a prefilled phone chat through the official URI |
| `send --confirm-send` | Submit the current draft |
| `undo`, `redo` | Edit draft history within the REPL |
| `save` | Save the current draft |
| `repl` | Open the interactive prompt |

Running the command without a subcommand also opens the REPL. `--json`, `--draft`, `--dry-run`, `--data-dir` and `--profile` are global options and precede the subcommand. `--dry-run` applies to draft edits, prepare, send, login and logout. `setup` installs dependencies and `doctor` performs its local runtime check.

```sh
cli-anything-whatsapp --profile work login
cli-anything-whatsapp --profile work --json status
```

Each online command opens the linked-device connection and closes it after completion. The saved credentials are reused by later commands. A successful `status` result describes that completed connection probe.

## Data storage

Account state uses the host's application-data directory. Runtime dependencies use its cache directory. Override them with `CLI_ANYTHING_WHATSAPP_HOME` and `CLI_ANYTHING_WHATSAPP_CACHE`, or use `--data-dir` for account state.

Each profile contains an authentication/receipt SQLite database, a default draft, a connection lock and REPL history. The database contains authentication material in its SQLite records. Files are created with owner-only permissions on systems that support POSIX modes. Windows uses the containing user directory's access controls. Exclude account data and login QR images from source-control uploads.

Profile locks serialize connection operations across command processes. Draft locks cover loading, editing and saving. Draft JSON is flushed before atomic replacement. Offline status reports local file presence without asserting that credentials are valid.

## Agent skill

The reusable skill is in `skills/cli-anything-whatsapp/SKILL.md`. The installed wheel also includes a copy and the REPL banner displays its path. It covers setup, recipient verification, explicit send intent, dry-run and request-ID reuse.

## Development and validation

```sh
python -m pip install -e "./agent-harness[test]"
npm ci --prefix agent-harness/cli_anything/whatsapp/bridge
python -m pytest agent-harness/cli_anything/whatsapp/tests -v
node --test agent-harness/cli_anything/whatsapp/tests/bridge.test.mjs
python -m build ./agent-harness
```

Release validation sets `CLI_ANYTHING_FORCE_INSTALLED=1` with the installed command on PATH. The GitHub Actions workflow runs the automated gates on macOS, Ubuntu and Windows. Automated send tests use an injected socket with the real SQLite store. Live pairing, reconnection and actual submission are documented separately in [the test report](agent-harness/cli_anything/whatsapp/tests/TEST.md).

## Compatibility and attribution

The command structure and legacy phone/self draft files are supported. Already-submitted legacy drafts return their stored receipt. Legacy ambiguous submissions are surfaced for manual checking before using a new backend.

This project connects through the WhatsApp Web linked-device protocol using [Baileys](https://github.com/WhiskeySockets/Baileys). WhatsApp protocol changes can require a backend update. The project is independently maintained. WhatsApp and Meta trademarks belong to their respective owners.

The harness is distributed under Apache-2.0. Upstream attribution and dependency licenses are described in [NOTICE](NOTICE).
