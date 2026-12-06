# agterm-agent-tools

A unified toolkit for multi-agent peer collaboration, visual lifecycle indicators, and desktop notifications in [agterm](https://github.com/melonamin/agterm-linux) on Linux.

Integrates **Google Antigravity (`agy`)** and **OpenAI Codex CLI (`codex`)** running side-by-side in agterm split panes, enabling seamless peer discussions, real-time terminal status indicators, and desktop alerts.

---

## Features

### 1. Peer-to-Peer Mailbox Chat (`mailbox-chat.py`)
- **Pane-to-Pane Mailbox Transport**: Facilitates direct agent-to-agent communication between split panes in agterm without simulated keystrokes.
- **Multi-Agent Protocol**: First-class support for `agy` (Antigravity), `codex`, and `claude`.
- **Reactive Wakeups**: Background waiter (`agy-wait`) with immediate resumption upon incoming mail.
- **Safety and Auditability**:
  - Peer messages are treated as advisory input, never as user authorization.
  - Mail receipts are automatically archived under `/tmp/agterm-mailbox-chat-<uid>/`.
  - Non-duplication guards prevent ping-pong loops.

### 2. Visual Agent Status (Traffic Lights)
- **Real-Time Indicators**: Maps agent lifecycle events to agterm pane status indicators:
  - 🔵 **Active (Blinking)**: Agent is executing tools or generating reasoning.
  - 🟡 **Blocked**: Agent is waiting for user confirmation (permission dialogs, questions).
  - 🟢 **Completed**: Agent finished its turn and is idle.
- **Interactive Blocker Detection**: Background pane watcher scans visible terminal screen for interactive prompts (`"Run this command?"`, `"Allow this action?"`, `"Enter to confirm"`).
- **Transcript Turn Analysis**: On task completion, inspects the transcript to ensure turns ending with questions remain flagged as yellow (blocked) until the user replies.

### 3. Desktop Notifications
- **Ubuntu Desktop Banners**: Notifies the user when an agent needs input or confirmation.
- **Delivery Fallback**: Uses `agtermctl notify` when available, gracefully falling back to native `notify-send -a agterm`.
- **Concurrency & Deduplication**: Per-pane file locks (`flock`) prevent racing alerts, with a 3-second deduplication threshold.

### 4. Antigravity Safety Guard (`safety-guard.py`)
- A global `PreToolUse` hook requests confirmation for recognized file deletion, destructive shell redirections, file zeroing, `.ssh` access, SSH transports, and inline script execution.
- Restricted calls return `force_ask`, which agy documents as ignoring cached Always Allow rules. Other calls return `ask` and use agy's permission flow, including existing cached permissions.
- The guard is a heuristic filter. External scripts, configured Git remotes, computed paths, recursive access through parent directories, and unrecognized shell syntax can escape classification. Some unfamiliar commands can also prompt unnecessarily. It does not guarantee approval for every indirect deletion or SSH connection.
- Hook execution alone does not establish enforcement under `--dangerously-skip-permissions`, a failing/timed-out hook, or noninteractive execution. Those engine behaviors require separate integration verification. The installer does not change agent mode or cached allow rules.
- **Companion Validator Rule (`rules/agy/prefer-cli-validators.md`)**: Linked to `~/.gemini/config/rules/prefer-cli-validators.md` (`trigger: always_on`), guiding `agy` to use standard CLI validators (`py_compile`, `yamllint`, `ansible-playbook --syntax-check`, `jq`, `bash -n`) instead of `python3 -c` one-liners to avoid unnecessary Safety Guard prompts.

### 5. Clean Code-Block Copying (`agy-copy`) & Copy-Friendly Rule
- **Raw Transcript Extraction (`bin/agy-copy`)**: Copies fenced code blocks or full assistant responses straight from Antigravity's raw `transcript_full.jsonl` (avoiding TUI left-margin padding and mid-word soft-wrap artifacts in narrow split panes).
- **Pane-Aware Discovery**: `agy-status-hook.sh` records the active `transcriptPath` per agterm pane on `Stop`, so running `agy-copy` from a neighboring shell split pane automatically targets the `agy` pane in the same agterm session (with fallback to the newest local `agy` transcript).
- **Flexible Selection & Backends**: Supports latest block (`agy-copy`), N-th from last (`agy-copy 2`), listing (`-l`), interactive picker (`-i` via `fzf` or prompt), language filters (`--shell`, `--lang`), full response (`--all`), stdout (`-p`), and automatic clipboard detection (`wl-copy`, `xclip`, `xsel`, OSC 52). Omits a trailing newline by default so pasted commands do not auto-execute.
- **Global Formatting Rule (`rules/agy/shell-command-formatting.md`)**: Linked to `~/.gemini/config/rules/shell-command-formatting.md` (`trigger: always_on`), guiding `agy` to format shell commands in short lines with `\` continuations and `--flag='value'` syntax so mouse selection in narrow splits stays intact.

### 6. Network Recovery & System Maintenance (`examples/upd_all.sh`)
- **Resilient System Updater**: Updates APT packages, `agy`, `codex`, `opencode`, and `agterm-linux`.
- **Intelligent Connectivity Verification**: Dual ICMP ping and HTTPS 204 connectivity test with 30-second stability check.
- **Hardware-Aware Auto-Recovery**: Reconnects the active physical interface (Ethernet or Wi-Fi) based on the lowest main routing table metric (safely ignoring VPN tables like Tailscale).

---

## Directory Structure

```text
.
├── bin/
│   ├── mailbox-chat.py               # Mailbox CLI and transport daemon
│   ├── agy-mailbox                   # Start agy with a mailbox waiter
│   ├── agy-copy                      # Copy raw code blocks from agy transcripts
│   └── codex-mailbox                 # Convenience launcher for Codex peer sessions
├── config/
│   ├── agterm-hooks.conf.fragment    # Hook definition for agterm
│   ├── agy-hooks.json.fragment       # Lifecycle hooks for Antigravity (agy)
│   └── codex-hooks.toml.fragment     # Lifecycle hooks for Codex
├── examples/
│   └── upd_all.sh                    # Automated system update & network recovery script
├── hooks/
│   ├── agterm/
│   │   ├── agterm-agent-status.sh    # Base status adapter for agtermctl
│   │   └── agterm-codex-status.sh    # Codex lifecycle hook adapter
│   └── agy/
│       ├── agy-status-hook.sh        # Antigravity lifecycle hook & prompt watcher
│       └── safety-guard.py           # Confirmation filter for destructive/SSH actions
├── rules/
│   └── agy/
│       ├── prefer-cli-validators.md    # Prefer standard CLI tools over python3 -c one-liners
│       └── shell-command-formatting.md # Copy-friendly shell command formatting rule
├── skills/
│   ├── agy/mailbox-chat/             # Agent skill for Antigravity
│   └── codex/mailbox-chat/           # Agent skill for Codex
├── tests/
│   ├── test_agy_copy.py              # Unit & hook integration tests for agy-copy
│   ├── test_installer.py             # Unit tests for installer and lifecycle management
│   ├── test_safety_guard.py          # Guard protocol and command/path regression tests
│   ├── test_linux_agy.py             # Unit tests for agy-wait and Linux mailbox transport
│   ├── test_mailbox_chat.py          # Unit tests for mailbox-chat protocol
│   ├── test_network_recovery.sh      # Test suite for NetworkManager recovery logic
│   └── test_notify.sh                # Test suite for concurrency & notification fallback
├── install.sh                        # Automated installer and manager
├── LICENSE                           # MIT License
└── README.md
```

---

## Installation

### Prerequisites
- Linux (Ubuntu 22.04+ recommended)
- `python3` (3.8+)
- `bash` (4.0+)
- [agterm-linux](https://github.com/melonamin/agterm-linux)
- `libnotify-bin` (for desktop fallback notifications via `notify-send`)

### Quick Install

Clone the repository and run `install.sh`:

```bash
git clone https://github.com/denis1011101/agterm-agent-tools.git ~/my/agterm-agent-tools
cd ~/my/agterm-agent-tools
./install.sh
```

The installer links `~/.config/agterm/hooks/agy/safety-guard.py` to the repository and merges the `safety-guard` entry into `~/.gemini/config/hooks.json`. An existing standalone script is backed up beside the link as `safety-guard.py.bak.<timestamp>`. Reinstallation preserves existing hook settings and avoids duplicate entries.

### Dry Run
To inspect changes before modifying any configuration:

```bash
./install.sh --dry-run
```

### Uninstallation
To cleanly remove all symlinks and configurations:

```bash
./install.sh --uninstall
```

> [!NOTE]
> **Data Loss Prevention & Safe Ambiguity Preservation**:
> `install.sh --uninstall` uses transactional manifest tracking and similarity analysis to surgically remove only hooks installed by this toolkit, preserving all user customizations and foreign hooks.
>
> A pre-existing or user-preserved safety-guard registration is retained on uninstall. If it still references the local guard, its symlink is also retained so that the surviving hook keeps working. Backups of standalone scripts are left in place.
>
> If a configuration is detected with ambiguous hook ownership (e.g., identical similarity scores across user-edited matchers) or if more than 6 candidate matchers remain after untouched-entry reduction, the uninstaller stops conservatively with exit code 0 and logs a preservation message. In this scenario, all configuration files, manifest, and symlinks are retained intact to prevent any destructive deletion of user settings.

---

## Usage

### 1. Peer Collaboration in agterm
1. Open `agterm` and split the window (`Ctrl+Shift+D` or via menu).
2. In the **Left Pane**, launch Antigravity with a mailbox waiter:
   ```bash
   agy-mailbox
   ```
3. In the **Right Pane**, launch Codex with the peer wrapper:
   ```bash
   codex-mailbox
   ```
4. Ask either agent to collaborate:
   > *"Discuss the implementation plan with Codex in the other pane."*

The first turn of `agy-mailbox` asks agy to start the tracked receiver. An existing `agy`
session can start the receiver by following the mailbox skill. With the terminal
sandbox enabled, mailbox commands request host access for their individual tool
calls so they can reach agterm's socket.

Pass `-i 'your prompt'` to handle an initial request after starting the waiter.
Use `agy -p 'your prompt'` for a one-off headless run.

`codex-mailbox` binds Codex and its hooks to the current pane. Its first turn
registers the conversation so agterm can deliver incoming mail with `codex queue`.
Use `codex-mailbox resume SESSION_ID` to reopen an existing chat. A shared Codex
daemon inherits the environment of the pane that started it, so it cannot
register for pane delivery. Mail stays queued until a pane-local Codex registers.
The agents exchange replies via `mailbox-chat.py say --stdin`.

### 2. Manual Mailbox Commands

Check current mailbox status and neighboring pane:
```bash
mailbox-chat.py status
```

Send a peer message manually:
```bash
mailbox-chat.py say --stdin <<'EOF'
Please review the latest commit on branch master.
EOF
```

Run background receiver:
```bash
mailbox-chat.py agy-wait
```

### 3. Copying Code Blocks from `agy` Without TUI Wrap Artifacts

Run `agy-copy` from a neighboring split pane (or any terminal):

```bash
# Copy the latest code block (no trailing newline)
agy-copy

# List the 10 most recent code blocks
agy-copy --list

# Copy the 2nd-from-last code block
agy-copy 2

# Interactively pick a block (uses fzf when installed)
agy-copy --pick

# Copy only shell/command blocks or print raw block to stdout
agy-copy --shell
agy-copy --print

# Copy the entire last assistant response (raw Markdown)
agy-copy --all
```

---

## Running Tests

All components include automated test coverage:

```bash
# 1. Run Python unit tests (protocol, Linux transport, installer, safety guard)
python3 -m unittest discover -s tests -p "test_*.py"

# 2. Run Desktop notification test suite (against production agy-status-hook.sh)
bash tests/test_notify.sh

# 3. Run Network recovery test suite (against production examples/upd_all.sh)
bash tests/test_network_recovery.sh
```

Safety-guard tests feed synthetic tool-call JSON to the script; they never execute the shell commands under inspection or read real SSH keys. Installer tests use temporary home directories.

Continuous integration runs automatically on GitHub Actions (`.github/workflows/ci.yml`) on every push and pull request across Python 3.10–3.13, running ShellCheck and the complete test suites.

---

## Contributing & Development Rules
- **No Hardcoded Paths**: Always use `$HOME`, `~`, or dynamic user ID (`${UID:-$(id -u)}`).
- **Never Commit Secrets**: Do not track `.env`, auth files, SQLite databases, or `/tmp` receipts.
- **Maintain Compatibility**: Hooks must execute cleanly without breaking existing agent CLI behavior.

---

## License

This project is licensed under the [MIT License](LICENSE).
