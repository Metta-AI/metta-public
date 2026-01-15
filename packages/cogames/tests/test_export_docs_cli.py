"""Tests for export_docs.py CLI commands using typer.testing.CliRunner."""

import os
import sys
import tempfile
import time
from pathlib import Path

import nbformat
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook
from typer.testing import CliRunner

# Add scripts directory to path so we can import export_docs
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from export_docs import app

runner = CliRunner()


def _create_notebook(*, cells: list[nbformat.NotebookNode]) -> nbformat.NotebookNode:
    """Create a notebook with the given cells."""
    nb = new_notebook()
    nb.cells = cells
    nb.metadata.kernelspec = {
        "name": "python3",
        "display_name": "Python 3",
        "language": "python",
    }
    nb.metadata.language_info = {
        "name": "python",
        "file_extension": ".py",
    }
    return nb


def _create_py_content() -> str:
    """Create minimal valid percent format Python content."""
    return """\
# ---
# jupyter:
#   jupytext:
#     text_representation:
#       extension: .py
#       format_name: percent
# ---

# %%
print('hello')
"""


# region nb-to-py CLI tests


def test_cli_nb_to_py_basic():
    """Test nb-to-py command creates .py file."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        nb = _create_notebook(cells=[new_code_cell("print('hello')")])
        nb_path = tmp_path / "test.ipynb"
        nbformat.write(nb, nb_path)

        result = runner.invoke(app, ["nb-to-py", str(nb_path)])

        assert result.exit_code == 0
        assert "Created" in result.output

        py_path = tmp_path / "test.py"
        assert py_path.exists()


def test_cli_nb_to_py_rejects_non_ipynb():
    """Test nb-to-py command rejects non-.ipynb files."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        py_path = tmp_path / "test.py"
        py_path.write_text("print('hello')")

        result = runner.invoke(app, ["nb-to-py", str(py_path)])

        assert result.exit_code == 1
        assert "expected .ipynb" in result.output


def test_cli_nb_to_py_rejects_missing_file():
    """Test nb-to-py command rejects missing files."""
    result = runner.invoke(app, ["nb-to-py", "/nonexistent/test.ipynb"])

    assert result.exit_code == 1
    assert "not found" in result.output


def test_cli_nb_to_py_prompts_on_newer_target():
    """Test nb-to-py prompts when .py file is newer than .ipynb."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        # Create notebook
        nb = _create_notebook(cells=[new_code_cell("old_code()")])
        nb_path = tmp_path / "test.ipynb"
        nbformat.write(nb, nb_path)

        # Create newer .py file
        py_path = tmp_path / "test.py"
        py_path.write_text(_create_py_content())

        # Make .py file newer
        time.sleep(0.1)  # Ensure time difference
        os.utime(py_path, (time.time() + 100, time.time() + 100))

        # Run nb-to-py, decline overwrite
        result = runner.invoke(app, ["nb-to-py", str(nb_path)], input="n\n")

        assert result.exit_code == 1
        assert "newer" in result.output.lower() or "overwrite" in result.output.lower()


def test_cli_nb_to_py_overwrites_when_confirmed():
    """Test nb-to-py overwrites when user confirms."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        # Create notebook
        nb = _create_notebook(cells=[new_code_cell("new_code()")])
        nb_path = tmp_path / "test.ipynb"
        nbformat.write(nb, nb_path)

        # Create newer .py file
        py_path = tmp_path / "test.py"
        py_path.write_text(_create_py_content())

        # Make .py file newer
        time.sleep(0.1)
        os.utime(py_path, (time.time() + 100, time.time() + 100))

        # Run nb-to-py, confirm overwrite
        result = runner.invoke(app, ["nb-to-py", str(nb_path)], input="y\n")

        assert result.exit_code == 0
        # File should be overwritten with new content
        assert "new_code" in py_path.read_text()


# endregion
# region py-to-nb CLI tests


def test_cli_py_to_nb_basic():
    """Test py-to-nb command creates .ipynb file."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        py_path = tmp_path / "test.py"
        py_path.write_text(_create_py_content())

        result = runner.invoke(app, ["py-to-nb", str(py_path), "--skip-rerun"])

        assert result.exit_code == 0
        assert "Created" in result.output

        nb_path = tmp_path / "test.ipynb"
        assert nb_path.exists()


def test_cli_py_to_nb_rejects_non_py():
    """Test py-to-nb command rejects non-.py files."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        nb_path = tmp_path / "test.ipynb"
        nb = _create_notebook(cells=[])
        nbformat.write(nb, nb_path)

        result = runner.invoke(app, ["py-to-nb", str(nb_path)])

        assert result.exit_code == 1
        assert "expected .py" in result.output


def test_cli_py_to_nb_rejects_missing_file():
    """Test py-to-nb command rejects missing files."""
    result = runner.invoke(app, ["py-to-nb", "/nonexistent/test.py"])

    assert result.exit_code == 1
    assert "not found" in result.output


def test_cli_py_to_nb_prompts_on_newer_target():
    """Test py-to-nb prompts when .ipynb file is newer than .py."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        # Create .py file
        py_path = tmp_path / "test.py"
        py_path.write_text(_create_py_content())

        # Create newer .ipynb file
        nb = _create_notebook(cells=[new_code_cell("newer_notebook_code()")])
        nb_path = tmp_path / "test.ipynb"
        nbformat.write(nb, nb_path)

        # Make .ipynb file newer
        time.sleep(0.1)
        os.utime(nb_path, (time.time() + 100, time.time() + 100))

        # Run py-to-nb, decline overwrite
        result = runner.invoke(app, ["py-to-nb", str(py_path), "--skip-rerun"], input="n\n")

        assert result.exit_code == 1
        assert "newer" in result.output.lower() or "overwrite" in result.output.lower()


# endregion
# region nb-to-md CLI tests


def test_cli_nb_to_md_basic():
    """Test nb-to-md command creates .md file."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        nb = _create_notebook(
            cells=[
                new_markdown_cell("# Hello"),
                new_code_cell("print('hello')"),
            ]
        )
        nb_path = tmp_path / "test.ipynb"
        nbformat.write(nb, nb_path)

        result = runner.invoke(app, ["nb-to-md", str(nb_path), "--skip-rerun"])

        assert result.exit_code == 0
        assert "Exporting" in result.output

        md_path = tmp_path / "test.md"
        assert md_path.exists()
        assert "# Hello" in md_path.read_text()


def test_cli_nb_to_md_rejects_non_ipynb():
    """Test nb-to-md command rejects non-.ipynb files."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        py_path = tmp_path / "test.py"
        py_path.write_text("print('hello')")

        result = runner.invoke(app, ["nb-to-md", str(py_path)])

        assert result.exit_code == 1
        assert "expected .ipynb" in result.output


# endregion
# region clean_notebook_metadata tests


def test_clean_notebook_metadata_strips_execution_timestamps():
    """Test that clean_notebook_metadata strips execution timestamps from cells."""
    import export_docs

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        # Create a notebook with execution metadata (as would be added by jupyter execute)
        nb = _create_notebook(cells=[new_code_cell("print('hello')")])
        nb.cells[0].metadata["execution"] = {
            "iopub.execute_input": "2024-01-15T10:00:00.000000Z",
            "iopub.status.busy": "2024-01-15T10:00:00.000000Z",
            "iopub.status.idle": "2024-01-15T10:00:00.100000Z",
            "shell.execute_reply": "2024-01-15T10:00:00.100000Z",
        }
        nb_path = tmp_path / "test.ipynb"
        nbformat.write(nb, nb_path)

        # Verify execution metadata is present before cleaning
        nb_before = nbformat.read(nb_path, as_version=4)
        assert "execution" in nb_before.cells[0].metadata

        # Run clean_notebook_metadata
        export_docs.clean_notebook_metadata(nb_path=nb_path)

        # Verify execution metadata is stripped
        nb_after = nbformat.read(nb_path, as_version=4)
        assert "execution" not in nb_after.cells[0].metadata, (
            "clean_notebook_metadata should strip cell.metadata.execution timestamps"
        )


# endregion
# region all command CLI tests


def test_cli_all_syncs_newer_ipynb_to_py(monkeypatch):
    """Test all command syncs .ipynb to .py when .ipynb is newer."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        # Create directory structure mimicking cogames
        (tmp_path / "scripts").mkdir()
        (tmp_path / "tutorials").mkdir()

        # Create .ipynb (will be newer)
        nb = _create_notebook(cells=[new_code_cell("notebook_code()")])
        nb_path = tmp_path / "README.ipynb"
        nbformat.write(nb, nb_path)

        # Create older .py
        py_path = tmp_path / "README.py"
        py_path.write_text(_create_py_content())

        # Make .ipynb newer
        time.sleep(0.1)
        os.utime(nb_path, (time.time() + 100, time.time() + 100))

        # Patch the root path detection
        import export_docs

        original_file = export_docs.__file__
        monkeypatch.setattr(export_docs, "__file__", str(tmp_path / "scripts" / "export_docs.py"))

        result = runner.invoke(app, ["all", "--skip-rerun"])

        # Restore
        monkeypatch.setattr(export_docs, "__file__", original_file)

        assert result.exit_code == 0
        # .py should be updated with notebook content
        assert "notebook_code" in py_path.read_text()
        # .md should be created
        assert (tmp_path / "README.md").exists()


def test_cli_all_syncs_newer_py_to_ipynb(monkeypatch):
    """Test all command syncs .py to .ipynb when .py is newer."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        # Create directory structure
        (tmp_path / "scripts").mkdir()
        (tmp_path / "tutorials").mkdir()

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
        nb = _create_notebook(cells=[new_code_cell("old_notebook_code()")])
        nb_path = tmp_path / "README.ipynb"
        nbformat.write(nb, nb_path)

        # Make .py newer
        time.sleep(0.1)
        os.utime(py_path, (time.time() + 100, time.time() + 100))

        # Patch the root path detection
        import export_docs

        original_file = export_docs.__file__
        monkeypatch.setattr(export_docs, "__file__", str(tmp_path / "scripts" / "export_docs.py"))

        result = runner.invoke(app, ["all", "--skip-rerun"])

        monkeypatch.setattr(export_docs, "__file__", original_file)

        assert result.exit_code == 0
        # .ipynb should be updated with .py content
        nb_result = nbformat.read(nb_path, as_version=4)
        assert "py_file_code" in nb_result.cells[0].source


def test_cli_all_creates_missing_py(monkeypatch):
    """Test all command creates .py when only .ipynb exists."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        # Create directory structure
        (tmp_path / "scripts").mkdir()
        (tmp_path / "tutorials").mkdir()

        # Create only .ipynb
        nb = _create_notebook(cells=[new_code_cell("only_notebook()")])
        nb_path = tmp_path / "README.ipynb"
        nbformat.write(nb, nb_path)

        # Patch the root path detection
        import export_docs

        original_file = export_docs.__file__
        monkeypatch.setattr(export_docs, "__file__", str(tmp_path / "scripts" / "export_docs.py"))

        result = runner.invoke(app, ["all", "--skip-rerun"])

        monkeypatch.setattr(export_docs, "__file__", original_file)

        assert result.exit_code == 0
        # .py should be created
        py_path = tmp_path / "README.py"
        assert py_path.exists()
        assert "only_notebook" in py_path.read_text()


def test_cli_all_creates_missing_ipynb(monkeypatch):
    """Test all command creates .ipynb when only .py exists."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        # Create directory structure
        (tmp_path / "scripts").mkdir()
        (tmp_path / "tutorials").mkdir()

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

        # Patch the root path detection
        import export_docs

        original_file = export_docs.__file__
        monkeypatch.setattr(export_docs, "__file__", str(tmp_path / "scripts" / "export_docs.py"))

        result = runner.invoke(app, ["all", "--skip-rerun"])

        monkeypatch.setattr(export_docs, "__file__", original_file)

        assert result.exit_code == 0
        # .ipynb should be created
        nb_path = tmp_path / "README.ipynb"
        assert nb_path.exists()
        nb = nbformat.read(nb_path, as_version=4)
        assert "only_py_file" in nb.cells[0].source


# endregion
