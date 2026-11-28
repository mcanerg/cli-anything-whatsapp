"""Installed-command workflows in isolated data directories."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


def _resolve_cli(name):
    path=shutil.which(name)
    if path:
        print(f'[_resolve_cli] Using installed command: {path}')
        return [path]
    if os.environ.get('CLI_ANYTHING_FORCE_INSTALLED')=='1':
        raise RuntimeError(f'{name} is missing. Install the built wheel first.')
    return [sys.executable,'-m','cli_anything.whatsapp.whatsapp_cli']


class TestCLISubprocess:
    @pytest.fixture(autouse=True)
    def isolated(self,tmp_path):
        self.directory=tmp_path
        self.environment={**os.environ,'CLI_ANYTHING_WHATSAPP_HOME':str(tmp_path/'state')}
        self.command=_resolve_cli('cli-anything-whatsapp')

    def run(self,*arguments,check=True):
        return subprocess.run([*self.command,'--json',*arguments],capture_output=True,text=True,
                              env=self.environment,timeout=60,check=check)

    def test_help(self):
        assert 'login' in self.run('--help').stdout

    def test_draft_round_trip(self):
        self.run('draft','new','--phone','+15555550100','--text','Hello, dünya')
        result=json.loads(self.run('draft','show').stdout)
        assert result['draft']['text']=='Hello, dünya'
        assert Path(result['path']).is_relative_to(self.directory)

    def test_offline_status_uses_isolated_home(self):
        result=json.loads(self.run('status','--offline').stdout)
        assert result['offline'] is True
        assert result['state_present'] is False

    def test_dry_run_keeps_draft_unchanged(self):
        self.run('draft','new','--self','--text','fixture')
        before=json.loads(self.run('draft','show').stdout)
        content=Path(before['path']).read_bytes()
        result=json.loads(self.run('--dry-run','send','--confirm-send').stdout)
        assert result['submitted'] is False and result['dry_run'] is True
        assert Path(before['path']).read_bytes()==content

    def test_prepare_dry_run_exports_official_url(self):
        self.run('draft','new','--phone','+15555550100','--text','Hello & world')
        result=json.loads(self.run('--dry-run','prepare').stdout)
        assert result['url'].startswith('whatsapp://send?')
        assert 'Hello%20%26%20world' in result['url']

    def test_invalid_profile_has_json_error(self):
        completed=self.run('--profile','../outside','status','--offline',check=False)
        assert completed.returncode!=0
        assert json.loads(completed.stdout)['ok'] is False

    def test_unknown_option_has_json_error(self):
        completed=self.run('--unknown',check=False)
        assert completed.returncode!=0
        assert json.loads(completed.stdout)['ok'] is False

    def test_backend_missing_is_actionable(self):
        self.environment['CLI_ANYTHING_WHATSAPP_CACHE']=str(self.directory/'empty-cache')
        completed=self.run('doctor',check=False)
        assert completed.returncode!=0
        assert 'setup' in json.loads(completed.stdout)['error']

    def test_concurrent_draft_edits_preserve_both_fields(self):
        path=self.directory/'shared.json'
        self.run('--draft',str(path),'draft','new','--phone','+15555550100','--text','first')
        common=[*self.command,'--json','--draft',str(path),'draft']
        first=subprocess.Popen([*common,'set-text','--text','second'],env=self.environment,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        second=subprocess.Popen([*common,'set-recipient','--phone','+15555550199'],env=self.environment,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        first.communicate(timeout=30);second.communicate(timeout=30)
        assert first.returncode==second.returncode==0
        saved=json.loads(path.read_text())
        assert saved['text']=='second' and saved['recipient']['phone']=='15555550199'

    @pytest.mark.parametrize('encoding', [None, 'cp1252'])
    def test_default_invocation_opens_repl_and_accepts_exit(self, encoding):
        if encoding:
            self.environment['PYTHONIOENCODING'] = encoding
        completed=subprocess.run(self.command,input='exit\n',capture_output=True,text=True,env=self.environment,timeout=15)
        assert completed.returncode==0
        assert 'whatsapp' in completed.stdout.lower()

    def test_repl_persists_mutations(self):
        completed=subprocess.run(self.command,input='draft new --self --text first\ndraft set-text --text second\nexit\n',
                                 capture_output=True,text=True,env=self.environment,timeout=15)
        assert completed.returncode==0,completed.stderr
        assert json.loads(self.run('draft','show').stdout)['draft']['text']=='second'

    def test_repl_dry_run_does_not_leak_into_a_later_save(self):
        completed=subprocess.run(self.command,input='--dry-run draft new --self --text fixture\nsave\nexit\n',
                                 capture_output=True,text=True,env=self.environment,timeout=15)
        assert completed.returncode==0
        assert not (Path(self.environment['CLI_ANYTHING_WHATSAPP_HOME'])/'profiles/default/draft.json').exists()
