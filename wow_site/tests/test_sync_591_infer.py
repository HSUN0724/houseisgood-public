from types import SimpleNamespace

from scripts import sync_591


def test_infer_step_runs_the_591_pipeline(monkeypatch):
    calls = []

    def run(cmd, check):
        calls.append((cmd, check))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(sync_591.subprocess, "run", run)

    sync_591._run_infer()

    cmd, check = calls[0]
    assert cmd[-1] == "--all"
    assert cmd[-2].endswith("infer.py")
    assert check is False
