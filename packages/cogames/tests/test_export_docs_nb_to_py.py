"""Tests for export_docs.py nb_to_py (notebook to Python percent format) functionality."""

import sys
import tempfile
from pathlib import Path

import nbformat
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook, new_output

# Add scripts directory to path so we can import export_docs
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from export_docs import sync_nb_to_py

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


def test_nb_to_py_basic():
    """Test basic notebook to .py conversion."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        nb = _create_notebook(
            cells=[
                new_markdown_cell("# Hello World"),
                new_code_cell("print('hello')"),
            ]
        )

        nb_path = tmp_path / "test.ipynb"
        nbformat.write(nb, nb_path)

        py_path = nb_path.with_suffix(".py")
        sync_nb_to_py(nb_path=nb_path, py_path=py_path)

        assert py_path.exists()
        assert py_path.suffix == ".py"

        content = py_path.read_text()
        assert "# %% [markdown]" in content
        assert "# Hello World" in content
        assert "# %%" in content
        assert "print('hello')" in content


def test_nb_to_py_percent_format():
    """Test that output is valid percent format with YAML header."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        nb = _create_notebook(cells=[new_code_cell("x = 1")])
        nb_path = tmp_path / "test.ipynb"
        nbformat.write(nb, nb_path)

        py_path = nb_path.with_suffix(".py")
        sync_nb_to_py(nb_path=nb_path, py_path=py_path)
        content = py_path.read_text()

        # Should have YAML header with jupytext metadata
        assert content.startswith("# ---")
        assert "jupytext:" in content
        assert "format_name: percent" in content


def test_nb_to_py_directives_preserved():
    """Test that #| directives are preserved in .py output."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        nb = _create_notebook(
            cells=[
                new_code_cell("#| hide\nsecret_code()"),
                new_code_cell("#| hide-input\ncompute()"),
                new_code_cell("#| hide-output\nnoisy_code()"),
                new_code_cell("#| collapse-input\nlong_code()"),
                new_code_cell("#| collapse-output\nverbose_code()"),
            ]
        )

        nb_path = tmp_path / "test.ipynb"
        nbformat.write(nb, nb_path)

        py_path = nb_path.with_suffix(".py")
        sync_nb_to_py(nb_path=nb_path, py_path=py_path)
        content = py_path.read_text()

        assert "#| hide" in content
        assert "#| hide-input" in content
        assert "#| hide-output" in content
        assert "#| collapse-input" in content
        assert "#| collapse-output" in content


def test_nb_to_py_outputs_stripped():
    """Test that outputs are not included in .py file (code only)."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        cell = new_code_cell("print('hello')")
        cell.outputs = [new_output(output_type="stream", name="stdout", text="hello\n")]

        nb = _create_notebook(cells=[cell])
        nb_path = tmp_path / "test.ipynb"
        nbformat.write(nb, nb_path)

        py_path = nb_path.with_suffix(".py")
        sync_nb_to_py(nb_path=nb_path, py_path=py_path)
        content = py_path.read_text()

        # Code should be present
        assert "print('hello')" in content
        # Output text should not be in the .py file (it's code only)
        # Note: "hello" appears in the code, so check for stream output markers instead
        assert "stdout" not in content.lower()


def test_nb_to_py_markdown_cells():
    """Test that markdown cells are converted to # %% [markdown] blocks."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        nb = _create_notebook(
            cells=[
                new_markdown_cell("# Title\n\nSome text here."),
                new_code_cell("code()"),
                new_markdown_cell("## Section\n\nMore text."),
            ]
        )

        nb_path = tmp_path / "test.ipynb"
        nbformat.write(nb, nb_path)

        py_path = nb_path.with_suffix(".py")
        sync_nb_to_py(nb_path=nb_path, py_path=py_path)
        content = py_path.read_text()

        # Count markdown cell markers
        assert content.count("# %% [markdown]") == 2
        assert "# Title" in content
        assert "# Some text here." in content
        assert "# ## Section" in content


def test_nb_to_py_multiple_code_cells():
    """Test that multiple code cells get separate %% markers."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)

        nb = _create_notebook(
            cells=[
                new_code_cell("cell1()"),
                new_code_cell("cell2()"),
                new_code_cell("cell3()"),
            ]
        )

        nb_path = tmp_path / "test.ipynb"
        nbformat.write(nb, nb_path)

        py_path = nb_path.with_suffix(".py")
        sync_nb_to_py(nb_path=nb_path, py_path=py_path)
        content = py_path.read_text()

        # Each code cell should have its own %% marker
        # Count lines that are exactly "# %%" (code cell markers, not markdown)
        code_cell_markers = [line for line in content.split("\n") if line.strip() == "# %%"]
        assert len(code_cell_markers) == 3

        assert "cell1()" in content
        assert "cell2()" in content
        assert "cell3()" in content
