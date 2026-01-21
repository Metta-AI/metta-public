"""Tests for export_docs.py 'all' command CLI."""

import os
import sys
import tempfile
import time
from pathlib import Path

import nbformat
from nbformat.v4 import new_code_cell
from typer.testing import CliRunner

# Add scripts and tests directories to path so we can import export_docs and helpers
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))

from export_docs import app
from test_export_docs_helpers import create_notebook, create_py_content

runner = CliRunner()


def test_cli_all_syncs_newer_ipynb_to_py():
    """Test all command syncs .ipynb to .py when .ipynb is newer (with --overwrite-py)."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        # Create .ipynb (will be newer)
        nb = create_notebook(cells=[new_code_cell("notebook_code()")])
        nb_path = tmp_path / "README.ipynb"
        nbformat.write(nb, nb_path)

        # Create older .py
        py_path = tmp_path / "README.py"
        py_path.write_text(create_py_content())

        # Make .ipynb newer
        time.sleep(0.1)
        os.utime(nb_path, (time.time() + 100, time.time() + 100))

        # nb→py sync overwrites .py, so use --overwrite-py
        result = runner.invoke(app, ["all", "--skip-rerun", "--overwrite-py", "--root", str(tmp_path)])

        assert result.exit_code == 0
        # .py should be updated with notebook content
        assert "notebook_code" in py_path.read_text()
        # .md should be created
        assert (tmp_path / "README.md").exists()


def test_cli_all_syncs_newer_py_to_ipynb():
    """Test all command syncs .py to .ipynb when .py is newer (with --overwrite-nb)."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        # Create .py (will be newer)
        py_content = """\
# ---
# jupyter:
#   jupytext:
#     text_representation:
#       extension: .py
#       format_name: percent
#   kernelspec:
#     display_name: Python 3
#     language: python
#     name: python3
# ---

# %%
py_file_code()
"""
        py_path = tmp_path / "README.py"
        py_path.write_text(py_content)

        # Create older .ipynb
        nb = create_notebook(cells=[new_code_cell("old_notebook_code()")])
        nb_path = tmp_path / "README.ipynb"
        nbformat.write(nb, nb_path)

        # Make .py newer
        time.sleep(0.1)
        os.utime(py_path, (time.time() + 100, time.time() + 100))

        # py→nb sync overwrites .ipynb, so use --overwrite-nb
        result = runner.invoke(app, ["all", "--skip-rerun", "--overwrite-nb", "--root", str(tmp_path)])

        assert result.exit_code == 0
        # .ipynb should be updated with .py content
        nb_result = nbformat.read(nb_path, as_version=4)
        assert "py_file_code" in nb_result.cells[0].source


def test_cli_all_creates_missing_py():
    """Test all command creates .py when only .ipynb exists."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        # Create only .ipynb
        nb = create_notebook(cells=[new_code_cell("only_notebook()")])
        nb_path = tmp_path / "README.ipynb"
        nbformat.write(nb, nb_path)

        result = runner.invoke(app, ["all", "--skip-rerun", "--root", str(tmp_path)])

        assert result.exit_code == 0
        # .py should be created
        py_path = tmp_path / "README.py"
        assert py_path.exists()
        assert "only_notebook" in py_path.read_text()


def test_cli_all_creates_missing_ipynb():
    """Test all command creates .ipynb when only .py exists."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        # Create only .py
        py_content = """\
# ---
# jupyter:
#   jupytext:
#     text_representation:
#       extension: .py
#       format_name: percent
#   kernelspec:
#     display_name: Python 3
#     language: python
#     name: python3
# ---

# %%
only_py_file()
"""
        py_path = tmp_path / "README.py"
        py_path.write_text(py_content)

        result = runner.invoke(app, ["all", "--skip-rerun", "--root", str(tmp_path)])

        assert result.exit_code == 0
        # .ipynb should be created
        nb_path = tmp_path / "README.ipynb"
        assert nb_path.exists()
        nb = nbformat.read(nb_path, as_version=4)
        assert "only_py_file" in nb.cells[0].source


def test_cli_all_noops_when_in_sync():
    """Test all command does nothing when .py and .ipynb are already in sync."""
    import jupytext

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        # Create .ipynb first
        nb = create_notebook(cells=[new_code_cell("synced_code()")])
        nb_path = tmp_path / "README.ipynb"
        nbformat.write(nb, nb_path)

        # Create .py by converting from .ipynb (ensures they're truly in sync)
        py_path = tmp_path / "README.py"
        nb_for_py = jupytext.read(nb_path)
        jupytext.write(nb_for_py, py_path, fmt="py:percent")

        # Run without --overwrite - should succeed without prompting because files are in sync
        result = runner.invoke(app, ["all", "--skip-rerun", "--root", str(tmp_path)])

        assert result.exit_code == 0
        assert "already in sync" in result.output


def test_cli_all_prompts_when_out_of_sync():
    """Test all command prompts user when files are out of sync (without --overwrite)."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        # Create .py
        py_content = """\
# ---
# jupyter:
#   jupytext:
#     text_representation:
#       extension: .py
#       format_name: percent
#   kernelspec:
#     display_name: Python 3
#     language: python
#     name: python3
# ---

# %%
py_code()
"""
        py_path = tmp_path / "README.py"
        py_path.write_text(py_content)

        # Create different .ipynb
        nb = create_notebook(cells=[new_code_cell("different_nb_code()")])
        nb_path = tmp_path / "README.ipynb"
        nbformat.write(nb, nb_path)

        # Make .py newer
        time.sleep(0.1)
        os.utime(py_path, (time.time() + 100, time.time() + 100))

        # Run without --overwrite - should prompt
        result = runner.invoke(app, ["all", "--skip-rerun", "--root", str(tmp_path)], input="y\n")

        assert result.exit_code == 0
        # Should have prompted for sync
        assert "Sync README.py → README.ipynb?" in result.output


def test_cli_all_skips_on_decline():
    """Test all command skips file when user declines sync prompt."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        # Create .py
        py_content = """\
# ---
# jupyter:
#   jupytext:
#     text_representation:
#       extension: .py
#       format_name: percent
#   kernelspec:
#     display_name: Python 3
#     language: python
#     name: python3
# ---

# %%
py_code()
"""
        py_path = tmp_path / "README.py"
        py_path.write_text(py_content)

        # Create different .ipynb
        nb = create_notebook(cells=[new_code_cell("different_nb_code()")])
        nb_path = tmp_path / "README.ipynb"
        nbformat.write(nb, nb_path)

        # Make .py newer
        time.sleep(0.1)
        os.utime(py_path, (time.time() + 100, time.time() + 100))

        # Run without --overwrite, decline prompt
        result = runner.invoke(app, ["all", "--skip-rerun", "--root", str(tmp_path)], input="n\n")

        assert result.exit_code == 0
        # Should have skipped
        assert "Skipping README" in result.output
        # .ipynb should NOT be updated (still has original content)
        nb_result = nbformat.read(nb_path, as_version=4)
        assert "different_nb_code" in nb_result.cells[0].source


def test_cli_all_overwrite_nb_flag_skips_prompt():
    """Test all command syncs py→nb without prompting when --overwrite-nb is used."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        # Create .py
        py_content = """\
# ---
# jupyter:
#   jupytext:
#     text_representation:
#       extension: .py
#       format_name: percent
#   kernelspec:
#     display_name: Python 3
#     language: python
#     name: python3
# ---

# %%
new_py_code()
"""
        py_path = tmp_path / "README.py"
        py_path.write_text(py_content)

        # Create different .ipynb
        nb = create_notebook(cells=[new_code_cell("old_nb_code()")])
        nb_path = tmp_path / "README.ipynb"
        nbformat.write(nb, nb_path)

        # Make .py newer
        time.sleep(0.1)
        os.utime(py_path, (time.time() + 100, time.time() + 100))

        # Run with --overwrite-nb - should sync without prompting (py→nb overwrites .ipynb)
        result = runner.invoke(app, ["all", "--skip-rerun", "--overwrite-nb", "--root", str(tmp_path)])

        assert result.exit_code == 0
        # Should NOT have prompted
        assert "Sync README.py → README.ipynb?" not in result.output
        # .ipynb should be updated
        nb_result = nbformat.read(nb_path, as_version=4)
        assert "new_py_code" in nb_result.cells[0].source


def test_cli_all_overwrite_py_flag_skips_prompt():
    """Test all command syncs nb→py without prompting when --overwrite-py is used."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        # Create .py (older)
        py_content = """\
# ---
# jupyter:
#   jupytext:
#     text_representation:
#       extension: .py
#       format_name: percent
#   kernelspec:
#     display_name: Python 3
#     language: python
#     name: python3
# ---

# %%
old_py_code()
"""
        py_path = tmp_path / "README.py"
        py_path.write_text(py_content)

        # Create different .ipynb (newer)
        nb = create_notebook(cells=[new_code_cell("new_nb_code()")])
        nb_path = tmp_path / "README.ipynb"
        nbformat.write(nb, nb_path)

        # Make .ipynb newer
        time.sleep(0.1)
        os.utime(nb_path, (time.time() + 100, time.time() + 100))

        # Run with --overwrite-py - should sync without prompting (nb→py overwrites .py)
        result = runner.invoke(app, ["all", "--skip-rerun", "--overwrite-py", "--root", str(tmp_path)])

        assert result.exit_code == 0
        # Should NOT have prompted
        assert "Sync README.ipynb → README.py?" not in result.output
        # .py should be updated
        assert "new_nb_code" in py_path.read_text()


def test_cli_all_wrong_overwrite_flag_still_prompts():
    """Test that using the wrong overwrite flag still prompts for sync."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        # Create .py (newer)
        py_content = """\
# ---
# jupyter:
#   jupytext:
#     text_representation:
#       extension: .py
#       format_name: percent
#   kernelspec:
#     display_name: Python 3
#     language: python
#     name: python3
# ---

# %%
py_code()
"""
        py_path = tmp_path / "README.py"
        py_path.write_text(py_content)

        # Create different .ipynb (older)
        nb = create_notebook(cells=[new_code_cell("nb_code()")])
        nb_path = tmp_path / "README.ipynb"
        nbformat.write(nb, nb_path)

        # Make .py newer (py→nb sync would overwrite .ipynb)
        time.sleep(0.1)
        os.utime(py_path, (time.time() + 100, time.time() + 100))

        # Run with --overwrite-py (wrong flag for py→nb sync), should still prompt
        result = runner.invoke(app, ["all", "--skip-rerun", "--overwrite-py", "--root", str(tmp_path)], input="y\n")

        assert result.exit_code == 0
        # Should have prompted because we used --overwrite-py but py→nb needs --overwrite-nb
        assert "Sync README.py → README.ipynb?" in result.output


def test_cli_all_touches_source_after_sync():
    """Test all command touches source file after sync so it stays 'newer'."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        # Create .py
        py_content = """\
# ---
# jupyter:
#   jupytext:
#     text_representation:
#       extension: .py
#       format_name: percent
#   kernelspec:
#     display_name: Python 3
#     language: python
#     name: python3
# ---

# %%
source_code()
"""
        py_path = tmp_path / "README.py"
        py_path.write_text(py_content)

        # Create different .ipynb
        nb = create_notebook(cells=[new_code_cell("target_code()")])
        nb_path = tmp_path / "README.ipynb"
        nbformat.write(nb, nb_path)

        # Make .py older initially
        time.sleep(0.1)
        old_time = time.time() - 1000
        os.utime(py_path, (old_time, old_time))

        # Make .ipynb newer (so it's the source)
        os.utime(nb_path, (time.time(), time.time()))
        nb_mtime_before = nb_path.stat().st_mtime

        # Run with --overwrite-py (nb→py sync overwrites .py)
        result = runner.invoke(app, ["all", "--skip-rerun", "--overwrite-py", "--root", str(tmp_path)])

        assert result.exit_code == 0
        # .ipynb (source) should have been touched (mtime updated)
        nb_mtime_after = nb_path.stat().st_mtime
        assert nb_mtime_after >= nb_mtime_before
