---
trigger: always_on
---
# Prefer Standard CLI Validators Over Inline Scripts

Avoid running inline interpreter scripts (`python3 -c`, `node -e`, `perl -e`, `ruby -e`, `php -r`) for routine syntax checks, parsing, or file inspection, because the Safety Guard hook requires interactive confirmation for dynamic inline script execution.

Use dedicated CLI tools or standard library modules instead:

- **Python syntax:** `python3 -m py_compile <file>` (if the workspace is read-only inside the sandbox, set `PYTHONPYCACHEPREFIX=/tmp/pycache python3 -m py_compile <file>`).
- **YAML / Ansible:** `yamllint <file>` or `ansible-playbook --syntax-check <playbook>` (or `yq` if installed).
- **JSON:** `jq empty <file>` / `jq . <file>` or `python3 -m json.tool <file> >/dev/null`.
- **Shell scripts:** `bash -n <script>` and `shellcheck <script>`.
- **Text inspection / filtering:** `rg`, `grep`, `awk`, `sed`, `head`, `tail`, `wc`, `sort`, `uniq`.

Only fall back to inline scripts (`python3 -c`, etc.) when no standard CLI tool can perform the check cleanly.
