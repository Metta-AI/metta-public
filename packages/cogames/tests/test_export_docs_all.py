"""Tests for export_docs.py 'all' command CLI."""

import os
import sys
import tempfile
import time
from pathlib import Path

import nbformat
from nbformat.v4 import new_code_cell
from typer.testing import CliRunner

# Add scripts directory to path so we can import export_docs
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from export_docs import app
from test_export_docs_helpers import create_notebook, create_py_content

runner = CliRunner()


def test_cli_all_syncs_newer_ipynb_to_py():
    """Test all command syncs .ipynb to .py when .ipynb is newer."""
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

        result = runner.invoke(app, ["all", "--skip-rerun", "--root", str(tmp_path)])

        assert result.exit_code == 0
        # .py should be updated with notebook content
        assert "notebook_code" in py_path.read_text()
        # .md should be created
        assert (tmp_path / "README.md").exists()


def test_cli_all_syncs_newer_py_to_ipynb():
    """Test all command syncs .py to .ipynb when .py is newer."""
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

        result = runner.invoke(app, ["all", "--skip-rerun", "--root", str(tmp_path)])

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
