import json
import sys

import security_scan as s

FAKE_HOOK = '''
import json, os, sys
p = json.load(sys.stdin)
assert os.environ["HOME"] != os.environ.get("REAL_HOME")
if "eval(" in p["tool_input"]["content"]:
    print("eval is dangerous in " + p["tool_input"]["file_path"], file=sys.stderr)
    sys.exit(2)
'''


def plugin_hook(home):
    hook = home / ".claude/plugins/cache/x/security-guidance/1.0/hooks/security_reminder_hook.py"
    hook.parent.mkdir(parents=True)
    hook.write_text(FAKE_HOOK)
    return hook


def test_finds_the_plugins_hook(tmp_path):
    assert s.find_hook(tmp_path) is None
    hook = plugin_hook(tmp_path)
    assert s.find_hook(tmp_path) == hook


def test_reports_each_flagged_file_with_the_hooks_words(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("REAL_HOME", str(tmp_path))
    hook = plugin_hook(tmp_path)
    bad, good = tmp_path / "bad.py", tmp_path / "good.py"
    bad.write_text("x = eval(input())\n")
    good.write_text("x = 1\n")
    assert s.main(["--hook", str(hook), str(bad), str(good)]) == 1
    found = json.loads(capsys.readouterr().out)
    assert [f["file"] for f in found] == [str(bad)]
    assert "eval is dangerous" in found[0]["warning"]
    assert not (tmp_path / ".claude/security_warnings_state").exists()


def test_clean_files_exit_0_and_missing_hook_exits_2(tmp_path, capsys):
    hook = plugin_hook(tmp_path)
    good = tmp_path / "good.py"
    good.write_text("x = 1\n")
    assert s.main(["--hook", str(hook), str(good)]) == 0
    assert s.main(["--hook", str(tmp_path / "nope.py"), str(good)]) == 2


# The plugin from version 2 on answers with JSON on stdout and exits 0, as Claude Code's PostToolUse hooks do.
JSON_HOOK = '''
import json, sys
p = json.load(sys.stdin)
out = {"metrics": {"pattern_hits": 0}}
if p["hook_event_name"] == "PostToolUse" and "eval(" in p["tool_input"]["content"]:
    out["hookSpecificOutput"] = {"hookEventName": "PostToolUse", "additionalContext": "eval() is a major risk"}
print(json.dumps(out))
'''


def synced_plugin(home, source, name="security-guidance"):
    """The plugin as claude.ai syncs it: in a folder named by an id, its name only in plugin.json."""
    root = home / ".claude/plugins/synced/org/30660c6c-4a3b"
    (root / "hooks").mkdir(parents=True)
    (root / ".claude-plugin").mkdir()
    (root / ".claude-plugin/plugin.json").write_text(json.dumps({"name": name}))
    (root / "hooks/hooks.json").write_text(json.dumps({"hooks": {"PostToolUse": [{"matcher": "Edit|Write"}]}}))
    hook = root / "hooks/security_reminder_hook.py"
    hook.write_text(source)
    return hook


def test_finds_a_synced_plugin_by_the_name_in_its_manifest(tmp_path):
    hook = synced_plugin(tmp_path, JSON_HOOK)
    assert s.find_hook(tmp_path) == hook


def test_another_plugins_hook_is_not_taken_for_it(tmp_path):
    synced_plugin(tmp_path, JSON_HOOK, name="something-else")
    assert s.find_hook(tmp_path) is None


def test_reads_a_warning_given_as_json_with_exit_code_0(tmp_path, capsys):
    hook = synced_plugin(tmp_path, JSON_HOOK)
    bad, good = tmp_path / "bad.js", tmp_path / "good.js"
    bad.write_text("eval(x)\n")
    good.write_text("let x = 1\n")
    assert s.main(["--hook", str(hook), str(bad), str(good)]) == 1
    assert json.loads(capsys.readouterr().out) == [{"file": str(bad), "warning": "eval() is a major risk"}]
    assert s.main(["--hook", str(hook), str(good)]) == 0


def test_a_hook_that_warns_about_nothing_is_an_error_not_a_pass(tmp_path, capsys):
    for silent in ("import sys; sys.stdin.read()", "print('{}')", "raise RuntimeError('broken')"):
        hook = tmp_path / "hook.py"
        hook.write_text(silent)
        good = tmp_path / "good.py"
        good.write_text("x = 1\n")
        assert s.main(["--hook", str(hook), str(good)]) == 2
        out = capsys.readouterr()
        assert out.out == "" and "security_scan:" in out.err


def test_the_plugins_own_notice_is_not_a_warning_about_a_file(tmp_path, capsys):
    notice = """
import os
if os.environ.get("ENABLE_CODE_SECURITY_REVIEW", "1") != "0":
    out["systemMessage"] = "the AI security review is not running: no credentials"
"""
    hook = synced_plugin(tmp_path, JSON_HOOK.replace("print(json.dumps(out))", notice + "print(json.dumps(out))"))
    good = tmp_path / "good.js"
    good.write_text("const a = 1;")
    assert s.main(["--hook", str(hook), str(good)]) == 0, capsys.readouterr().out
