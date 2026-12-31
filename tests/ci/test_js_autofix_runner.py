"""js-autofix must ask for a runner this repository has, or it queues until GitHub drops it."""

from pathlib import Path

from hermes_yaml import safe_load

WORKFLOW = Path(__file__).resolve().parents[2] / ".github/workflows/js-autofix.yml"


def test_every_job_uses_a_github_hosted_runner():
    jobs = safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]
    assert {job["runs-on"] for job in jobs.values()} == {"ubuntu-24.04"}
    # Blacksmith's checkout needs a Blacksmith runner.
    assert "useblacksmith/" not in WORKFLOW.read_text(encoding="utf-8")
