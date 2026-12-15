#!/usr/bin/env python3
"""Run the Security Guidance plugin's hook over files, as if Claude were writing each one.

    security_scan.py [--hook PATH] FILE...

The security-guidance plugin warns only when Claude edits a file. For a QA run, this
feeds each file to the plugin's own hook as a Write of its current contents and
collects what the hook says. --hook defaults to the first security_reminder_hook.py
found under ~/.claude/plugins (where Claude Code installs and syncs plugins).

Each file gets its own session id and a scratch HOME, so the hook's warn-once state
neither hides a warning nor touches your real ~/.claude.

Prints a JSON list of {"file", "warning"}: candidates, not verdicts. The hook matches
patterns; read each hit before you call it a finding.
Exits 0 with no warnings, 1 with some, 2 when the hook can't be found or run.
Standard library only.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HOOK_NAME = "security_reminder_hook.py"


def find_hook(home=None):
    root = Path(home or Path.home()) / ".claude" / "plugins"
    if not root.is_dir():
        return None
    hits = sorted(p for p in root.rglob(HOOK_NAME) if "security-guidance" in str(p))
    return hits[0] if hits else None


def run_hook(hook, path, index, scratch):
    try:
        content = Path(path).read_text(errors="replace")
    except OSError as e:
        return f"could not read the file: {e}"
    payload = {"session_id": f"sdlc-qa-{index}", "hook_event_name": "PreToolUse", "tool_name": "Write",
               "tool_input": {"file_path": str(Path(path).resolve()), "content": content}}
    env = dict(os.environ, HOME=scratch, ENABLE_SECURITY_REMINDER="1")
    proc = subprocess.run([sys.executable, str(hook)], input=json.dumps(payload), capture_output=True,
                          text=True, env=env, timeout=60)
    if proc.returncode == 0:
        return None
    return (proc.stderr or proc.stdout).strip() or f"hook exited {proc.returncode} with no message"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--hook")
    ap.add_argument("files", nargs="*")
    args = ap.parse_args(argv)
    hook = Path(args.hook) if args.hook else find_hook()
    if not hook or not hook.is_file():
        print("security_scan: security-guidance hook not found; install the plugin or pass --hook", file=sys.stderr)
        return 2
    found = []
    with tempfile.TemporaryDirectory() as scratch:
        (Path(scratch) / ".claude").mkdir()
        for i, f in enumerate(args.files):
            try:
                warning = run_hook(hook, f, i, scratch)
            except (OSError, subprocess.SubprocessError) as e:
                print(f"security_scan: could not run {hook}: {e}", file=sys.stderr)
                return 2
            if warning:
                found.append({"file": f, "warning": warning})
    print(json.dumps(found, indent=2, ensure_ascii=False))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
