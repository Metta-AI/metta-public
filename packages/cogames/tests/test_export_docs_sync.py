"""Verify notebook documentation stays in sync."""

import subprocess
from pathlib import Path


def test_notebook_docs_in_sync():
    """Run export_docs check command to verify all formats are in sync."""
    cogames_dir = Path(__file__).parent.parent
    result = subprocess.run(
        ["python", "scripts/export_docs.py", "check", "--skip-rerun"],
        cwd=cogames_dir,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, (
        f"Notebook documentation is out of sync!\n"
        f"{result.stdout}\n{result.stderr}\n\n"
        f"To fix: run 'python scripts/export_docs.py all' in packages/cogames/"
    )
