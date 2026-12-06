#!/usr/bin/env python3
"""Unit and integration tests for bin/agy-copy and transcript tracking."""

from __future__ import annotations

import base64
from importlib.machinery import SourceFileLoader
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
AGY_COPY_PATH = REPO_ROOT / "bin" / "agy-copy"
HOOK_SCRIPT = REPO_ROOT / "hooks" / "agy" / "agy-status-hook.sh"


def load_agy_copy_module():
    loader = SourceFileLoader("agy_copy_mod", str(AGY_COPY_PATH))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[loader.name] = module
    loader.exec_module(module)
    return module


agy_copy = load_agy_copy_module()


def write_transcript(path: Path, steps: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as stream:
        for step in steps:
            stream.write(json.dumps(step, ensure_ascii=False) + "\n")


class TestAgyCopyParsing(unittest.TestCase):
    def test_extract_backtick_tilde_and_nested_fences(self):
        md = (
            "Here is a command:\n"
            "```bash\n"
            "docker exec bastion_db \\\n"
            "  mongo pritunl --quiet --eval='db.test.find()'\n"
            "```\n\n"
            "Inline ```code``` should not start a fence.\n\n"
            "````markdown\n"
            "Example:\n"
            "```sh\n"
            "echo nested\n"
            "```\n"
            "````\n\n"
            "~~~python\n"
            "print('hi')\n"
            "~~~\n"
        )
        blocks = agy_copy.extract_code_blocks(md)
        self.assertEqual(len(blocks), 3)
        self.assertEqual(blocks[0].lang, "bash")
        self.assertEqual(
            blocks[0].content,
            "docker exec bastion_db \\\n  mongo pritunl --quiet --eval='db.test.find()'",
        )
        self.assertEqual(blocks[1].lang, "markdown")
        self.assertIn("```sh\necho nested\n```", blocks[1].content)
        self.assertEqual(blocks[2].lang, "python")
        self.assertEqual(blocks[2].content, "print('hi')")

    def test_extract_indented_fence_strips_only_fence_indent(self):
        md = (
            "  ```bash\n"
            "  echo one\n"
            "    echo two\n"
            "  ```\n"
        )
        blocks = agy_copy.extract_code_blocks(md)
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0].content, "echo one\n  echo two")

    def test_collect_blocks_order_and_language_filters(self):
        responses = [
            {
                "step_index": 1,
                "content": "```python\nprint(1)\n```\n```bash\necho first\n```",
            },
            {
                "step_index": 3,
                "content": "No code block here, just a follow-up.",
            },
            {
                "step_index": 5,
                "content": "```json\n{\"ok\": true}\n```\n```sh\necho latest\n```",
            },
        ]
        all_blocks = agy_copy.collect_code_blocks(responses)
        self.assertEqual([b.content for b in all_blocks], [
            "echo latest",
            '{"ok": true}',
            "echo first",
            "print(1)",
        ])

        shell_blocks = agy_copy.collect_code_blocks(responses, shell_only=True)
        self.assertEqual([b.content for b in shell_blocks], ["echo latest", "echo first"])

        py_blocks = agy_copy.collect_code_blocks(responses, langs={"python"})
        self.assertEqual([b.content for b in py_blocks], ["print(1)"])


class TestAgyCopyDiscoveryAndCli(unittest.TestCase):
    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp(prefix="test-agy-copy-"))
        self.home = self.temp_dir / "home"
        self.tmp = self.temp_dir / "tmp"
        self.home.mkdir(parents=True)
        self.tmp.mkdir(parents=True)

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def run_cli(
        self,
        args: list[str],
        *,
        env_extra: dict[str, str] | None = None,
        detach_tty: bool = False,
    ):
        env = os.environ.copy()
        env["HOME"] = str(self.home)
        env["TMPDIR"] = str(self.tmp)
        for key in ("AGTERM_SESSION_ID", "AGTERM_PANE_ID", "AGTERM_PANE", "WAYLAND_DISPLAY", "DISPLAY"):
            env.pop(key, None)
        if env_extra:
            env.update(env_extra)
        return subprocess.run(
            [sys.executable, str(AGY_COPY_PATH)] + args,
            env=env,
            text=True,
            capture_output=True,
            start_new_session=detach_tty,
            timeout=10,
        )

    def test_prefers_transcript_full_over_compact(self):
        logs_dir = self.home / ".gemini/antigravity-cli/brain/conv-1/.system_generated/logs"
        compact = logs_dir / "transcript.jsonl"
        full = logs_dir / "transcript_full.jsonl"
        write_transcript(compact, [
            {"source": "MODEL", "type": "PLANNER_RESPONSE", "content": "```bash\ntruncated\n```"}
        ])
        write_transcript(full, [
            {"source": "MODEL", "type": "PLANNER_RESPONSE", "content": "```bash\nfull-untruncated-command\n```"}
        ])

        r = self.run_cli(["--transcript", str(compact), "--print"])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, "full-untruncated-command")

    def test_hook_records_transcript_and_neighboring_pane_finds_it(self):
        logs_dir = self.home / ".gemini/antigravity-cli/brain/conv-pane/.system_generated/logs"
        transcript = logs_dir / "transcript.jsonl"
        full = logs_dir / "transcript_full.jsonl"
        cmd_text = (
            "docker exec bastion_db \\\n"
            "  mongo pritunl --quiet --eval='db.servers_output.find().limit(10)'"
        )
        write_transcript(transcript, [
            {"source": "MODEL", "type": "PLANNER_RESPONSE", "content": f"Run:\n```bash\n{cmd_text}\n```"}
        ])
        write_transcript(full, [
            {"source": "MODEL", "type": "PLANNER_RESPONSE", "content": f"Run:\n```bash\n{cmd_text}\n```"}
        ])

        mock_bin = self.temp_dir / "mock_bin"
        mock_bin.mkdir()
        status_stub = mock_bin / "status-stub.sh"
        status_stub.write_text("#!/bin/sh\nexit 0\n")
        status_stub.chmod(0o755)

        hook_env = os.environ.copy()
        hook_env["HOME"] = str(self.home)
        hook_env["TMPDIR"] = str(self.tmp)
        hook_env["AGTERM_SESSION_ID"] = "sess-42"
        hook_env["AGTERM_PANE_ID"] = "pane-left"
        hook_env["AGTERM_STATUS_SCRIPT"] = str(status_stub)
        hook_payload = json.dumps({"transcriptPath": str(transcript), "fullyIdle": True})
        hook_proc = subprocess.run(
            ["bash", str(HOOK_SCRIPT), "stop"],
            input=hook_payload,
            env=hook_env,
            text=True,
            capture_output=True,
            timeout=10,
        )
        self.assertEqual(hook_proc.returncode, 0, hook_proc.stderr)

        # Running agy-copy from the neighboring pane in the same agterm session
        # should automatically locate pane-left's transcript.
        r = self.run_cli(
            ["--print"],
            env_extra={"AGTERM_SESSION_ID": "sess-42", "AGTERM_PANE_ID": "pane-right"},
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, cmd_text)

    def test_brain_fallback_picks_newest_conversation(self):
        old_full = self.home / ".gemini/antigravity-cli/brain/old/.system_generated/logs/transcript_full.jsonl"
        new_full = self.home / ".gemini/antigravity-cli/brain/new/.system_generated/logs/transcript_full.jsonl"
        write_transcript(old_full, [
            {"source": "MODEL", "type": "PLANNER_RESPONSE", "content": "```bash\necho old\n```"}
        ])
        write_transcript(new_full, [
            {"source": "MODEL", "type": "PLANNER_RESPONSE", "content": "```bash\necho new\n```"}
        ])
        now = time.time()
        os.utime(old_full, (now - 60, now - 60))
        os.utime(new_full, (now, now))

        r = self.run_cli(["--print"])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, "echo new")

    def test_list_index_all_newline_and_clipboard_backend(self):
        transcript = self.temp_dir / "t.jsonl"
        write_transcript(transcript, [
            {
                "source": "MODEL",
                "type": "PLANNER_RESPONSE",
                "content": "First:\n```bash\necho one\n```\nSecond:\n```bash\necho two\n```",
            }
        ])

        r_list = self.run_cli(["--transcript", str(transcript), "--list"])
        self.assertEqual(r_list.returncode, 0, r_list.stderr)
        self.assertIn("1. [bash] (1L) echo two", r_list.stdout)
        self.assertIn("2. [bash] (1L) echo one", r_list.stdout)

        r_idx2 = self.run_cli(["--transcript", str(transcript), "2", "--print", "--newline"])
        self.assertEqual(r_idx2.returncode, 0, r_idx2.stderr)
        self.assertEqual(r_idx2.stdout, "echo one\n")

        r_all = self.run_cli(["--transcript", str(transcript), "--all", "--print"])
        self.assertEqual(r_all.returncode, 0, r_all.stderr)
        self.assertIn("First:\n```bash\necho one\n```", r_all.stdout)

        # Mock wl-copy clipboard backend
        mock_bin = self.temp_dir / "clip_bin"
        mock_bin.mkdir()
        captured_file = self.temp_dir / "clipboard.txt"
        wl_copy = mock_bin / "wl-copy"
        wl_copy.write_text(f"#!/bin/sh\ncat > '{captured_file}'\n")
        wl_copy.chmod(0o755)

        r_copy = self.run_cli(
            ["--transcript", str(transcript)],
            env_extra={
                "PATH": f"{mock_bin}:{os.environ.get('PATH', '')}",
                "WAYLAND_DISPLAY": "wayland-0",
            },
        )
        self.assertEqual(r_copy.returncode, 0, r_copy.stderr)
        self.assertEqual(captured_file.read_text(encoding="utf-8"), "echo two")
        self.assertIn("via wl-copy", r_copy.stderr)

    def test_osc52_clipboard_encoding(self):
        transcript = self.temp_dir / "osc.jsonl"
        write_transcript(transcript, [
            {"source": "MODEL", "type": "PLANNER_RESPONSE", "content": "```sh\necho osc52\n```"}
        ])
        r = self.run_cli(["--transcript", str(transcript), "--osc52"], detach_tty=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        expected_b64 = base64.b64encode(b"echo osc52").decode("ascii")
        self.assertIn(f"\033]52;c;{expected_b64}\a", r.stdout)


if __name__ == "__main__":
    unittest.main()
