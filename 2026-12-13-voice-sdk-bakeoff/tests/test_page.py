"""Runs tests/page_check.js (puppeteer: desktop + phone, light + dark) when node and puppeteer exist.

Set NODE_PATH to the node_modules that holds puppeteer@23 (e.g. /tmp/pp/node_modules).
Screenshots go to a temp dir so the committed shots/ are not touched.
"""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _has_puppeteer() -> bool:
    if not shutil.which("node"):
        return False
    r = subprocess.run(["node", "-e", "require.resolve('puppeteer')"], capture_output=True,
                       env=os.environ.copy())
    return r.returncode == 0


@pytest.mark.skipif(not (ROOT / "index.html").exists(), reason="build the page first: python3 build_page.py")
@pytest.mark.skipif(not _has_puppeteer(), reason="node + puppeteer not found (set NODE_PATH)")
def test_page_check(tmp_path):
    r = subprocess.run(["node", str(ROOT / "tests" / "page_check.js"), str(tmp_path)],
                       capture_output=True, text=True, timeout=180, env=os.environ.copy())
    assert r.returncode == 0, r.stdout + r.stderr
    assert "all passed" in r.stdout
    assert len(list(tmp_path.glob("*.png"))) >= 4
