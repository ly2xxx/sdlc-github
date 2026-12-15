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
