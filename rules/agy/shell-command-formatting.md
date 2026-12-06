---
trigger: always_on
---
# Copy-Friendly Shell Commands

When presenting shell commands for the user to copy and run in a terminal (especially in narrow split panes):

- Always wrap commands in fenced code blocks (` ```bash ` or ` ```sh `), never as plain text where Markdown rendering can eat trailing backslashes or alter quotes.
- Break long commands onto multiple short lines (target <= 50 characters per line) using trailing `\` continuations at argument, flag, or pipe boundaries so narrow terminals do not wrap mid-word.
- Prefer `--flag='value'` (attached with `=`) over `--flag 'value'` for long inline arguments such as `--eval`, `--filter`, or `--format`, so visual line wraps never separate a flag from its value or glue them together.
- When embedding a query, expression, or script inside quotes (e.g. `mongo --eval='...'`, `python3 -c '...'`, `jq '...'`), split the embedded expression across short lines inside the quotes rather than writing one long horizontal line.
- Keep commands valid when copied with 2–4 leading TUI margin spaces on each line; avoid heredocs with unindented terminators when a quoted multi-line string or pipe works cleanly, or use `<<-'EOF'` with tabs when indentation-safe heredocs are needed.
