#!/usr/bin/env python3
"""Run the Security Guidance plugin's hook over files, as if Claude were writing each one.

    security_scan.py [--hook PATH] FILE...

The security-guidance plugin warns only when Claude edits a file. For a QA run, this
feeds each file to the plugin's own hook as a Write of its current contents and
collects what the hook says: a message on stderr with exit code 2 (older versions), or
JSON on stdout with exit code 0 (from version 2). --hook defaults to the plugin's
security_reminder_hook.py under ~/.claude/plugins, found by folder name or, where the
folder is an id, by the name in the plugin's plugin.json.

First the hook is given a file it must warn about. If it says nothing, the scan stops
with exit code 2, so a hook this script can't read is never reported as a clean result.

Each file gets its own session id and a scratch HOME, so the hook's warn-once state
neither hides a warning nor touches your real ~/.claude.

Prints a JSON list of {"file", "warning"}: candidates, not verdicts. The hook matches
patterns; read each hit before you call it a finding.
Exits 0 with no warnings, 1 with some, 2 when the hook can't be found, run or understood.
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
PLUGIN = "security-guidance"
CANARY = "function run(input) { return eval(input); }\n"


class HookError(Exception):
    """The hook did not do its work, so its silence means nothing."""


def plugin_name(hook):
    """The name in the plugin.json of the plugin this hook belongs to, or None."""
    try:
        return json.loads((hook.parent.parent / ".claude-plugin" / "plugin.json").read_text()).get("name")
    except (OSError, ValueError, AttributeError):
        return None


def find_hook(home=None):
    root = Path(home or Path.home()) / ".claude" / "plugins"
    if not root.is_dir():
        return None
    hits = sorted(p for p in root.rglob(HOOK_NAME) if PLUGIN in str(p) or plugin_name(p) == PLUGIN)
    return hits[0] if hits else None


def event_for(hook):
    """The event the plugin listens to: PostToolUse where its hooks.json says so, else PreToolUse."""
    try:
        registered = json.loads((hook.parent / "hooks.json").read_text()).get("hooks", {})
    except (OSError, ValueError, AttributeError):
        return "PreToolUse"
    return "PostToolUse" if "PostToolUse" in registered else "PreToolUse"


def spoken(stdout):
    """What the hook's JSON reply tells Claude or the user, or None."""
    said = []
    for line in stdout.splitlines():
        try:
            reply = json.loads(line)
        except ValueError:
            continue
        if isinstance(reply, dict):
            specific = reply.get("hookSpecificOutput") or {}
            said += [specific.get("additionalContext"), specific.get("permissionDecisionReason"),
                     reply.get("reason"), reply.get("systemMessage")]
    return "\n".join(x.strip() for x in said if x and x.strip()) or None


def run_hook(hook, path, index, scratch):
    try:
        content = Path(path).read_text(errors="replace")
    except OSError as e:
        return f"could not read the file: {e}"
    payload = {"session_id": f"sdlc-qa-{index}", "hook_event_name": event_for(hook), "tool_name": "Write",
               "tool_input": {"file_path": str(Path(path).resolve()), "content": content}, "tool_response": {}}
    # The plugin's AI review of commits plays no part here. Left on, its notice that it has no
    # credentials would be taken for a warning about a file.
    env = dict(os.environ, HOME=scratch, ENABLE_SECURITY_REMINDER="1", ENABLE_CODE_SECURITY_REVIEW="0")
    proc = subprocess.run([sys.executable, str(hook)], input=json.dumps(payload), capture_output=True,
                          text=True, env=env, timeout=60)
    if proc.returncode == 0:
        return spoken(proc.stdout)
    if proc.returncode != 2:
        raise HookError(f"it exited {proc.returncode}: {(proc.stderr or proc.stdout).strip()[-300:]}")
    return (proc.stderr or proc.stdout).strip() or "hook exited 2 with no message"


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
        canary = Path(scratch) / "canary.js"
        canary.write_text(CANARY)
        try:
            if not run_hook(hook, canary, "canary", scratch):
                raise HookError("it gave no warning for a test file that calls eval(), so its silence proves nothing")
            for i, f in enumerate(args.files):
                warning = run_hook(hook, f, i, scratch)
                if warning:
                    found.append({"file": f, "warning": warning})
        except (HookError, OSError, subprocess.SubprocessError) as e:
            print(f"security_scan: could not use {hook}: {e}", file=sys.stderr)
            return 2
    print(json.dumps(found, indent=2, ensure_ascii=False))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
