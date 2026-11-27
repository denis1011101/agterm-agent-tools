import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from unittest import mock
from pathlib import Path
from test_mailbox_chat import mc, FakeRun, SID, LEFT


class LauncherTests(unittest.TestCase):
    def run_launcher(self, *args):
        with tempfile.TemporaryDirectory() as directory:
            agy = Path(directory) / 'agy'
            agy.write_text('#!/usr/bin/env python3\nimport json, sys\nprint(json.dumps(sys.argv[1:]))\n')
            agy.chmod(0o755)
            launcher = Path(__file__).resolve().parents[1] / 'bin/agy-mailbox'
            return subprocess.run([launcher, *args], env={**os.environ, 'AGY_BIN': str(agy)},
                                  text=True, capture_output=True, timeout=5)

    def test_startup_prompt_is_combined_with_mailbox_setup(self):
        prompt = "Review 'two files'.\nReturn findings only."
        for option in (('-i', prompt), ('--prompt-interactive=' + prompt,)):
            with self.subTest(option=option):
                result = self.run_launcher('--model', 'gemini', *option, '--mode=auto')
                self.assertEqual(result.returncode, 0, result.stderr)
                args = json.loads(result.stdout)
                self.assertEqual(args[0], '--prompt-interactive')
                self.assertIn('agy-wait', args[1])
                self.assertTrue(args[1].endswith(prompt))
                self.assertEqual(args[2:], ['--model', 'gemini', '--mode=auto'])

    def test_headless_flags_and_missing_prompt_are_rejected(self):
        for options in (('-p', 'review'), ('--print=review',), ('--prompt', 'review')):
            with self.subTest(options=options):
                result = self.run_launcher(*options)
                self.assertEqual(result.returncode, 2)
                self.assertIn('requires an interactive session', result.stderr)
                self.assertEqual(result.stdout, '')
        result = self.run_launcher('-i')
        self.assertEqual(result.returncode, 2)
        self.assertIn('requires a prompt', result.stderr)


class LinuxAgyTests(unittest.TestCase):
    def test_agy_hook_requests_host_access_for_the_waiter(self):
        fake = FakeRun()
        with tempfile.TemporaryDirectory() as d, mock.patch.object(mc, 'STATE_DIR', Path(d)), \
             mock.patch.dict(os.environ, AGTERM_SESSION_ID=SID, AGTERM_PANE_ID=LEFT), \
             mock.patch.object(mc, 'hook_event', return_value={'invocationNum': 1}), \
             mock.patch.object(mc, 'find_agy_pid', return_value=os.getpid()), \
             mock.patch.object(mc, 'is_agy_headless', return_value=False), \
             mock.patch.object(mc, 'run', fake), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(mc.agy_hook(), 0)
        note = json.loads(out.getvalue())['injectSteps'][0]['ephemeralMessage']
        self.assertIn('BypassSandbox=true', note)
        self.assertIn('agy-wait', note)
        self.assertIn('IsDaemon=false', note)

    def test_proc(self):
        self.assertTrue(mc.process_argv(os.getpid()))
        self.assertTrue(os.path.isabs(mc.executable_path(os.getpid())))
        self.assertIsNone(mc.process_argv(999999999))
        self.assertIsNone(mc.executable_path(999999999))

    def test_receive_and_cleanup(self):
        message = {'id': 'M1', 'body': '[peer chat] hello'}
        fake = FakeRun(mailboxes={f'{SID}:{LEFT}': [message]})
        with tempfile.TemporaryDirectory() as d, mock.patch.object(mc, 'STATE_DIR', Path(d)), \
             mock.patch.dict(os.environ, AGTERM_SESSION_ID=SID, AGTERM_PANE_ID=LEFT), \
             mock.patch.object(mc, 'find_agy_pid', return_value=os.getpid()), \
             mock.patch.object(mc, 'run', fake), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(mc.agy_wait(), 0)
            self.assertIn('hello', out.getvalue())
            self.assertFalse(os.path.exists(mc.state_path(f'agy-{LEFT}.json')))
            self.assertEqual(mc.read_json(mc.state_path(f'agy-{LEFT}-last-mail.json'))['messages'], [message])
            self.assertFalse(fake.mailboxes[f'{SID}:{LEFT}'])

    def test_failure_cleans_registration(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(mc, 'STATE_DIR', Path(d)), \
             mock.patch.dict(os.environ, AGTERM_SESSION_ID=SID, AGTERM_PANE_ID=LEFT), \
             mock.patch.object(mc, 'find_agy_pid', return_value=os.getpid()), \
             mock.patch.object(mc.time, 'sleep', side_effect=mc.ChatError('stop_loop')), \
             mock.patch.object(mc.Waiter, 'peek', side_effect=mc.ChatError('failed')):
            with self.assertRaises(mc.ChatError):
                mc.agy_wait()
            self.assertFalse(os.path.exists(mc.state_path(f'agy-{LEFT}.json')))

    def test_receiver_rejects_stale_or_wrong_session(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(mc, 'STATE_DIR', Path(d)):
            p = mc.state_path(f'agy-{LEFT}.json')
            mc.write_json(p, {'session': SID, 'pid': os.getpid(), 'agy_pid': os.getpid()})
            self.assertEqual(mc.receiver(SID, LEFT), 'agy')
            self.assertEqual(mc.receiver('other', LEFT), 'none')
            mc.write_json(p, {'session': SID, 'pid': 999999999, 'agy_pid': os.getpid()})
            self.assertEqual(mc.receiver(SID, LEFT), 'none')
            mc.write_json(p, {'session': SID, 'pid': os.getpid(), 'agy_pid': 999999999})
            self.assertEqual(mc.receiver(SID, LEFT), 'none')
