"""#1496: an image installs the core-runtime wheel its wait step downloaded.

The publish workflows wait until pip resolves the new core-runtime, then the
Docker build ran ``pip install`` against the index a second time; a different
CDN edge did not list the release yet and the build failed (v2.12.1, v3.3.0).
The wait step now downloads into the build context and the Dockerfile installs
from there, so the build does not depend on the index listing the release.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[2]

IMAGES = [
    (".github/workflows/publish-docker-core-engine.yml", "Build and push core-engine"),
    (
        ".github/workflows/publish-docker-audit-gate.yml",
        "Build and push core-audit-gate",
    ),
]


def _steps(workflow: str) -> list[dict]:
    jobs = yaml.safe_load((ROOT / workflow).read_text())["jobs"]
    (job,) = jobs.values()
    return job["steps"]


@pytest.mark.parametrize(("workflow", "build_name"), IMAGES)
def test_build_installs_the_wheel_the_wait_step_downloaded(
    workflow: str, build_name: str
) -> None:
    steps = _steps(workflow)
    (wait,) = [s for s in steps if "pip download" in str(s.get("run", ""))]
    (build,) = [s for s in steps if s.get("name") == build_name]

    dest = re.search(r'--dest "\$GITHUB_WORKSPACE/([^"]+)"', wait["run"])
    assert dest, "the wait step must download into the checkout (build context)"
    wheel_dir = Path(dest.group(1))

    context = Path(build["with"]["context"])
    dockerfile = (ROOT / build["with"]["file"]).read_text()
    copy = re.search(r"^COPY (\S+) /tmp/wheels/$", dockerfile, re.M)
    assert copy, "the Dockerfile must copy the downloaded wheel into the image"
    assert (ROOT / context / copy.group(1)).resolve() == (ROOT / wheel_dir).resolve()
    assert "--find-links /tmp/wheels" in dockerfile
    # The folder exists in a fresh checkout, so the build (and the action,
    # built from the root Dockerfile) never fails on a missing COPY source.
    assert (ROOT / wheel_dir).is_dir()
