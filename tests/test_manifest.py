"""The manifest and the test requirements name the same library version."""

import json
from pathlib import Path

ROOT = Path(__file__).parent.parent


def test_library_is_pinned_alike() -> None:
    manifest = json.loads((ROOT / "custom_components/habits_connect/manifest.json").read_text())
    [requirement] = manifest["requirements"]
    name, url = requirement.split("@", 1)
    assert f"{name} @ {url}" in (ROOT / "requirements_test.txt").read_text().splitlines()
