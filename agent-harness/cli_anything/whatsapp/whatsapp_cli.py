#!/usr/bin/env python3
"""Standalone CLI and REPL for a linked WhatsApp account."""
from __future__ import annotations

from dataclasses import dataclass
from functools import wraps
import json
from pathlib import Path
import shlex
import sys
import subprocess
import uuid

import click
from click.core import ParameterSource

from .core.draft import build_url, new_draft, set_recipient, set_text
from .core.session import Session
from .utils.repl_skin import ReplSkin
from .utils import standalone_backend as backend, whatsapp_backend

_json_output = False


@dataclass
class State:
    session: Session
    dry_run: bool = False
    root: Path | None = None
    profile: str = "default"


def output(data, message: str = "") -> None:
    if _json_output:
        click.echo(json.dumps(data, ensure_ascii=False, indent=2, default=str))
    elif message:
        click.echo(message)
    else:
        click.echo(json.dumps(data, ensure_ascii=False, indent=2, default=str))


def guarded(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as error:
            raise click.ClickException(str(error)) from error
    return wrapper


@click.group(invoke_without_command=True)
@click.option("--json", "use_json", is_flag=True, help="JSON output.")
@click.option("--draft", "draft_path", type=click.Path(path_type=Path), default=None,
              help="Draft JSON path.")
@click.option("--dry-run", is_flag=True, help="Do not open WhatsApp or save draft changes.")
@click.option("--data-dir", type=click.Path(path_type=Path), default=None, help="Account state directory.")
@click.option("--profile", default="default", help="Named linked-device profile.")
@click.pass_context
def cli(ctx, use_json, draft_path, dry_run, data_dir, profile):
    """CLI-Anything harness for WhatsApp linked devices."""
    global _json_output
    _json_output = use_json
    previous = ctx.obj if isinstance(ctx.obj, State) else None
    root = data_dir.expanduser().resolve() if data_dir else (previous.root if previous else backend.data_root())
    if previous and ctx.get_parameter_source("profile") != ParameterSource.COMMANDLINE:
        profile = previous.profile
    backend.profile_path(root, profile)
    reuse = previous and previous.root == root and previous.profile == profile and draft_path is None
    if reuse and not dry_run:
        session = previous.session
    else:
        selected_path = previous.session.path if reuse else (draft_path or root / "profiles" / profile / "draft.json")
        session = Session(selected_path)
    ctx.obj = State(session, dry_run, root, profile)
    if ctx.invoked_subcommand is None:
        ctx.invoke(repl)
    elif ctx.invoked_subcommand in {"draft", "send", "prepare", "save", "undo", "redo"}:
        ctx.with_resource(ctx.obj.session.transaction())


@cli.result_callback()
def auto_save(result, **kwargs):
    state = click.get_current_context().obj
    if state and state.session.modified and not state.dry_run:
        state.session.save()


@cli.command("setup")
@guarded
def setup():
    """Install the locked Node backend dependencies."""
    output(backend.setup())


@cli.command("doctor")
@click.pass_obj
@guarded
def doctor(state: State):
    """Verify the real Node, Baileys and SQLite runtime without connecting."""
    output(backend.request("doctor", root=state.root, profile=state.profile))


@cli.command("status")
@click.option("--offline", is_flag=True, help="Inspect local setup without connecting.")
@click.pass_obj
@guarded
def status(state: State, offline):
    """Check the standalone linked-device connection."""
    result = backend.offline_status(state.root, state.profile) if offline else backend.request(
        "status", root=state.root, profile=state.profile)
    output(result)


@cli.command("login")
@click.option("--qr-file", type=click.Path(path_type=Path), help="Write a refreshing QR PNG to this path.")
@click.pass_obj
@guarded
def login(state: State, qr_file):
    """Pair a linked device and persist its credentials."""
    if state.dry_run:
        output({"ok": True, "dry_run": True, "operation": "login"})
        return
    if qr_file:
        qr_file = qr_file.expanduser().resolve()
        qr_file.parent.mkdir(parents=True, exist_ok=True)

    def display_qr(event):
        click.echo("Scan this QR in WhatsApp > Linked devices > Link a device.", err=True)
        click.echo(event["terminal"], err=True)
        if event.get("qrFile"):
            click.echo("QR image updated at " + event["qrFile"], err=True)

    output(backend.request("login", root=state.root, profile=state.profile,
                           qrFile=str(qr_file) if qr_file else None, on_qr=display_qr))


@cli.command("logout")
@click.option("--confirm-logout", is_flag=True, help="Revoke this linked device.")
@click.pass_obj
@guarded
def logout(state: State, confirm_logout):
    """Revoke the current profile's linked device."""
    if not confirm_logout:
        raise ValueError("Use --confirm-logout to revoke this linked device.")
    if state.dry_run:
        output({"ok": True, "dry_run": True, "operation": "logout"})
        return
    output(backend.request("logout", root=state.root, profile=state.profile))


@cli.group("draft")
def draft_group():
    """Create and edit a local message draft."""


@draft_group.command("new")
@click.option("--phone", default="", help="International recipient number.")
@click.option("--self", "self_chat", is_flag=True, help="Use the linked account's own chat.")
@click.option("--name", default="", help="Optional recipient label.")
@click.option("--text", default="", help="Message text.")
@click.pass_obj
@guarded
def draft_new(state: State, phone, self_chat, name, text):
    """Create a new draft."""
    if not phone and not self_chat:
        raise ValueError("Choose --phone or --self for the new draft.")
    value = new_draft(phone=phone, name=name, text=text, self_chat=self_chat)
    state.session.replace(value)
    output({"ok": True, "created": True, "draft": value, "path": str(state.session.path)})


@draft_group.command("set-recipient")
@click.option("--phone", default="", help="International recipient number.")
@click.option("--self", "self_chat", is_flag=True, help="Use the linked account's own chat.")
@click.option("--name", default="", help="Optional recipient label.")
@click.pass_obj
@guarded
def draft_recipient(state: State, phone, self_chat, name):
    """Set or replace the recipient."""
    if bool(phone) == bool(self_chat):
        raise ValueError("Choose exactly one of --phone or --self.")
    current = state.session.ensure()
    value = set_recipient(current, phone, name=name, self_chat=self_chat)
    state.session.replace(value)
    output({"ok": True, "recipient": value["recipient"], "path": str(state.session.path)})


@draft_group.command("set-text")
@click.option("--text", required=True, help="Message text.")
@click.pass_obj
@guarded
def draft_text(state: State, text):
    """Set the message text."""
    value = set_text(state.session.ensure(), text)
    state.session.replace(value)
    output({"ok": True, "text": value["text"], "path": str(state.session.path)})


@draft_group.command("show")
@click.pass_obj
@guarded
def draft_show(state: State):
    """Show the current draft."""
    output({"ok": True, "draft": state.session.ensure(), "path": str(state.session.path)})


@cli.command("prepare")
@click.pass_obj
@guarded
def prepare(state: State):
    """Open WhatsApp with the current draft prefilled; do not press Send."""
    value = state.session.ensure()
    if value["recipient"]["target"] == "self":
        output({"ok": True, "prepared": True, "opened": False, "method": "standalone-baileys",
                "self_chat": True, "note": "Use send --confirm-send to submit this draft."})
        return
    url = build_url(value)
    result = whatsapp_backend.prepare(url, dry_run=state.dry_run)
    output(result, "WhatsApp chat opened with the draft text." )


@cli.command("send")
@click.option("--phone", default=None, help="Override recipient number.")
@click.option("--self", "self_chat", is_flag=True, help="Override recipient with the owner's self chat.")
@click.option("--text", default=None, help="Override message text.")
@click.option("--confirm-send", is_flag=True,
              help="Submit through the standalone linked-device connection.")
@click.pass_obj
@guarded
def send(state: State, phone, self_chat, text, confirm_send):
    """Prepare a draft and optionally submit it with explicit confirmation."""
    value = state.session.ensure()
    if phone is not None and self_chat:
        raise ValueError("--phone and --self cannot be combined.")
    if phone is not None or self_chat:
        value = set_recipient(value, phone or "", name=value.get("recipient", {}).get("name", ""), self_chat=self_chat)
        state.session.replace(value)
    if text is not None:
        value = set_text(value, text)
        state.session.replace(value)
    recipient = "self" if value["recipient"]["target"] == "self" else "+" + value["recipient"]["phone"]
    if confirm_send:
        if not value["text"].strip():
            raise ValueError("Message text must contain a non-whitespace character.")
        if state.dry_run:
            output({"ok": True, "prepared": True, "submitted": False,
                    "method": "standalone-baileys", "dry_run": True, "recipient": recipient})
            return
        previous = value.get("send_result") or {}
        legacy_pending = value.get("request_id") and not value.get("send_backend")
        request_id = value.get("request_id") or str(uuid.uuid4())
        if previous.get("state") == "submitted":
            sent = previous
        elif legacy_pending:
            sent = {"state": "unknown", "requestId": request_id,
                    "messageId": previous.get("messageId"),
                    "note": "Check the previous backend's result before creating another message."}
        else:
            value["request_id"] = request_id
            value["send_backend"] = "standalone-baileys"
            state.session.draft = value
            state.session.modified = True
            state.session.save()
            sent = backend.request("send", root=state.root, profile=state.profile,
                                   to=recipient, text=value["text"], requestId=request_id)
        value["send_result"] = sent
        state.session.draft = value
        state.session.modified = True
        state.session.save()
        output({"ok": sent.get("state") == "submitted", "prepared": True,
                "submitted": sent.get("state") == "submitted", "method": "standalone-baileys",
                "request_id": request_id, "submit": sent})
        return
    if value["recipient"]["target"] == "self":
        output({"ok": True, "prepared": True, "submitted": False,
                "method": "standalone-baileys", "note": "Use --confirm-send to submit."})
        return
    url = build_url(value)
    opened = whatsapp_backend.prepare(url, dry_run=state.dry_run)
    result = {"ok": True, "prepared": opened, "submitted": False, "method": "official-url-scheme"}
    output(result)


@cli.command("undo")
@click.pass_obj
@guarded
def undo(state: State):
    """Undo the latest draft mutation."""
    output({"ok": True, "draft": state.session.undo()})


@cli.command("redo")
@click.pass_obj
@guarded
def redo(state: State):
    """Redo the latest draft mutation."""
    output({"ok": True, "draft": state.session.redo()})


@cli.command("save")
@click.pass_obj
@guarded
def save(state: State):
    """Save the draft JSON explicitly."""
    output({"ok": True, "saved": str(state.session.save()), "draft": state.session.ensure()})


@cli.command("repl")
@click.pass_obj
def repl(state: State):
    """Start the interactive REPL."""
    skin = ReplSkin("whatsapp", version="2.0.0", history_file=str(state.session.path.parent / "history"))
    interactive = sys.stdin.isatty() and sys.stdout.isatty()
    if interactive:
        skin.print_banner()
        skin.help({
            "setup": "Install the standalone backend.",
            "login": "Pair a linked WhatsApp device.",
            "status": "Check the linked-device connection.",
            "draft new": "Create a draft (--phone or --self).",
            "draft set-recipient": "Set the recipient number.",
            "draft set-text": "Set message text.",
            "draft show": "Show the draft.",
            "prepare": "Open the prefilled chat.",
            "send": "Prepare and optionally submit.",
            "save": "Save the draft.",
            "exit": "Leave the REPL.",
        })
        pt_session = skin.create_prompt_session()
        commands = iter(lambda: skin.get_input(pt_session), None)
    else:
        click.echo("CLI-Anything WhatsApp v2.0.0")
        commands = iter(sys.stdin.readline, "")
    try:
        for line in commands:
            if line.strip().lower() in {"exit", "quit"}:
                break
            if not line.strip():
                continue
            try:
                cli.main(args=shlex.split(line), standalone_mode=False,
                         prog_name="cli-anything-whatsapp", obj=state)
            except click.ClickException as error:
                error.show()
    finally:
        if interactive:
            skin.print_goodbye()


def main():
    try:
        cli.main(standalone_mode=False)
    except click.ClickException as error:
        if "--json" in sys.argv[1:]:
            click.echo(json.dumps({"ok": False, "error": error.format_message()}, ensure_ascii=False))
        else:
            error.show()
        raise SystemExit(error.exit_code)
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as error:
        if "--json" in sys.argv[1:]:
            click.echo(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False))
        else:
            click.echo("Error: " + str(error), err=True)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
