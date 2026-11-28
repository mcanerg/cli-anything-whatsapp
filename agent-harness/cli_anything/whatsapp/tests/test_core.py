"""Draft compatibility, locked state and standalone request invariants."""
import json
import os
from pathlib import Path
from unittest.mock import patch
import uuid

from click.testing import CliRunner
import pytest

from cli_anything.whatsapp.core import draft
from cli_anything.whatsapp.core.session import Session
from cli_anything.whatsapp.whatsapp_cli import cli
from cli_anything.whatsapp.utils import standalone_backend as backend
from cli_anything.whatsapp.utils import whatsapp_backend


def invoke(path, *arguments):
    return CliRunner().invoke(cli, ['--json', '--draft', str(path), *arguments])


def test_phone_validation():
    assert draft.normalize_phone('+1 (555) 555-0100') == '15555550100'
    for invalid in ['abc', '+12', '1234567890123456', '+1;touch /tmp/x']:
        with pytest.raises(ValueError): draft.normalize_phone(invalid)


def test_text_validation():
    assert draft.normalize_text('Hello, dünya') == 'Hello, dünya'
    for invalid in ['x' * (draft.MAX_TEXT + 1), 'x\0y', None]:
        with pytest.raises(ValueError): draft.normalize_text(invalid)


def test_url_encoding():
    value = draft.new_draft('+15555550100', 'Hello & dünya')
    assert 'Hello%20%26%20d%C3%BCnya' in draft.build_url(value)


def test_legacy_phone_draft_is_readable(tmp_path):
    value = draft.new_draft('+15555550100', 'old')
    value['version'] = '1.0'
    value['recipient'].pop('target')
    path = tmp_path/'old.json'
    path.write_text(json.dumps(value))
    assert draft.load_draft(path)['recipient']['target'] == 'phone'


def test_same_content_keeps_submission_identity():
    value = draft.new_draft('+15555550100', 'same')
    value.update(request_id=str(uuid.uuid4()), send_result={'state':'submitted'})
    assert draft.set_text(value, 'same')['request_id'] == value['request_id']
    assert draft.set_recipient(value, '+15555550100')['request_id'] == value['request_id']


def test_editing_a_submitted_message_creates_new_intent():
    value = draft.new_draft('+15555550100', 'old')
    value.update(request_id=str(uuid.uuid4()), send_result={'state':'submitted'})
    result = draft.set_text(value, 'new')
    assert result['request_id'] is None
    assert result['send_result'] is None


@pytest.mark.parametrize('state', ['unknown', 'sending', None])
def test_ambiguous_send_cannot_be_overwritten_by_edit(state):
    value = draft.new_draft('+15555550100', 'old')
    value.update(request_id=str(uuid.uuid4()), send_result={'state':state})
    with pytest.raises(ValueError): draft.set_text(value, 'new')
    with pytest.raises(ValueError): draft.set_recipient(value, '+15555550199')


def test_atomic_draft_permissions_and_round_trip(tmp_path):
    path = tmp_path/'draft.json'
    session = Session(path)
    with session.transaction():
        session.replace(draft.new_draft('+15555550100', 'first'))
        session.save()
    assert Session(path).open()['text'] == 'first'
    if os.name != 'nt': assert path.stat().st_mode & 0o077 == 0
    assert not list(tmp_path.glob('.draft.json*'))


def test_undo_redo_only_changes_draft_state(tmp_path):
    session = Session(tmp_path/'draft.json')
    session.replace(draft.new_draft('+15555550100', 'first'))
    session.replace(draft.set_text(session.ensure(), 'second'))
    assert session.undo()['text'] == 'first'
    assert session.redo()['text'] == 'second'


def test_corrupt_draft_is_rejected(tmp_path):
    path = tmp_path/'draft.json'
    path.write_text('{broken')
    with pytest.raises(ValueError): draft.load_draft(path)


def test_dry_run_never_calls_backend_or_changes_draft(tmp_path):
    path = tmp_path/'draft.json'
    assert invoke(path, 'draft', 'new', '--self', '--text', 'fixture').exit_code == 0
    before = path.read_bytes()
    with patch.object(backend, 'request') as call:
        result = invoke(path, '--dry-run', 'send', '--confirm-send')
    assert result.exit_code == 0, result.output
    call.assert_not_called()
    assert path.read_bytes() == before


def test_request_id_is_durable_before_submission(tmp_path):
    path = tmp_path/'draft.json'
    invoke(path, 'draft', 'new', '--self', '--text', 'fixture')
    ids = []
    def send(operation, **arguments):
        saved = json.loads(path.read_text())
        assert saved['request_id'] == arguments['requestId']
        assert saved['send_backend'] == 'standalone-baileys'
        ids.append(arguments['requestId'])
        return {'state':'submitted','messageId':'fixture-id','requestId':arguments['requestId']}
    with patch.object(backend, 'request', side_effect=send):
        assert invoke(path, 'send', '--confirm-send').exit_code == 0
        assert invoke(path, 'send', '--confirm-send').exit_code == 0
    assert len(ids) == 1


def test_unknown_result_is_rechecked_with_the_same_id(tmp_path):
    path = tmp_path/'draft.json'
    invoke(path, 'draft', 'new', '--self', '--text', 'fixture')
    ids = []
    def send(operation, **arguments):
        ids.append(arguments['requestId'])
        return {'state':'unknown','messageId':None}
    with patch.object(backend, 'request', side_effect=send):
        invoke(path, 'send', '--confirm-send')
        invoke(path, 'send', '--confirm-send')
    assert len(ids) == 2 and ids[0] == ids[1]


def test_legacy_ambiguous_receipt_does_not_replay_through_new_backend(tmp_path):
    path = tmp_path/'draft.json'
    value = draft.new_draft(text='fixture', self_chat=True)
    value.update(version='1.2',request_id=str(uuid.uuid4()),send_result={'state':'unknown'})
    draft.save_draft(path,value)
    with patch.object(backend, 'request') as send:
        result = invoke(path,'send','--confirm-send')
    assert result.exit_code == 0
    send.assert_not_called()
    assert json.loads(result.output)['submit']['state'] == 'unknown'


def test_repeated_override_does_not_reset_receipt(tmp_path):
    path = tmp_path/'draft.json'
    value = draft.new_draft('+15555550100','fixture')
    request_id = str(uuid.uuid4())
    value.update(request_id=request_id,send_result={'state':'submitted','messageId':'fixture-id'})
    draft.save_draft(path,value)
    with patch.object(backend, 'request') as send:
        result = invoke(path,'send','--phone','+15555550100','--text','fixture','--confirm-send')
    assert result.exit_code == 0
    send.assert_not_called()
    assert json.loads(result.output)['request_id'] == request_id


def test_profile_path_traversal_is_rejected(tmp_path):
    with pytest.raises(ValueError): backend.profile_path(tmp_path,'../auth')


def test_missing_node_has_actionable_error():
    with patch.object(backend.shutil,'which',return_value=None):
        with pytest.raises(RuntimeError,match='Node.js 24'):backend.node_command()


def test_old_node_is_rejected():
    with patch.object(backend.shutil,'which',return_value='/fixture/node'), patch.object(
            backend.subprocess,'run',return_value=type('Result',(),{'stdout':'v20.0.0\n'})()):
        with pytest.raises(RuntimeError,match='Node.js 24'):backend.node_command()


def test_prepare_dry_run_is_portable_and_does_not_start_process():
    with patch.object(whatsapp_backend.subprocess,'run') as run:
        result=whatsapp_backend.prepare('whatsapp://send?phone=15555550100&text=fixture',dry_run=True)
    run.assert_not_called()
    assert result['opened'] is False


def test_failed_request_preserves_identity_for_retry(tmp_path):
    path=tmp_path/'draft.json'
    invoke(path,'draft','new','--self','--text','fixture')
    with patch.object(backend,'request',side_effect=RuntimeError('fixture interruption')):
        assert invoke(path,'send','--confirm-send').exit_code!=0
    saved_id=json.loads(path.read_text())['request_id']
    with patch.object(backend,'request',return_value={'state':'unknown','messageId':None}) as send:
        invoke(path,'send','--confirm-send')
    assert send.call_args.kwargs['requestId']==saved_id


def test_dry_run_rejects_empty_submission(tmp_path):
    path=tmp_path/'draft.json'
    invoke(path,'draft','new','--self','--text',' ')
    with patch.object(backend,'request') as send:
        assert invoke(path,'--dry-run','send','--confirm-send').exit_code!=0
    send.assert_not_called()


def test_windows_npm_wrapper_uses_node_script(tmp_path):
    wrapper=tmp_path/'npm.cmd'
    wrapper.write_text('@fixture')
    script=tmp_path/'node_modules/npm/bin/npm-cli.js'
    script.parent.mkdir(parents=True)
    script.write_text('// fixture')
    with patch.object(backend.shutil,'which',return_value=str(wrapper)):
        assert backend.npm_command('node')==['node',str(script)]
