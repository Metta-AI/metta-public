#!/usr/bin/env python3
"""
Sync cogames docs between .ipynb, .py, and .md formats.

Commands available:
  - nb_to_py: Convert notebook to .py percent format (strips outputs, keeps code)
  - py_to_nb: Convert .py to notebook (runs notebook by default to populate outputs)
  - nb_to_md: Export a single notebook to markdown (reruns notebook by default to update outputs)
  - all: Resyncs README and tutorials/ .py/.ipynb files with each other and exports to markdown
  - check: Verify that .py, .ipynb, and .md files are all in sync (without modifying files)

Directives (first line of code cell):
  # <<hide>>            - skip entire cell (code + output)
  # <<hide-input>>      - skip code, show output only
  # <<hide-output>>     - show code, skip output
  # <<collapse-input>>  - wrap code in <details>
  # <<collapse-output>> - wrap output in <details>

Placeholders (in markdown cells):
  <<colab-link>>        - replaced with Colab URL for this notebook

Tests for this file are in tests/test_export_docs_*.py
"""

import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Annotated, TypedDict

import jupytext
import nbformat
import typer
from nbconvert import MarkdownExporter
from nbconvert.preprocessors import Preprocessor, TagRemovePreprocessor
from nbstripout import strip_output

app = typer.Typer(help="Sync cogames docs between .ipynb, .py, and .md formats")


def _format_file(path: Path) -> None:
    """Run formatter on a generated file (prettier for md).

    Note: We don't run ruff on .py files because it converts # <<directive>>
    to # < <directive> > (adds spaces), which breaks directive parsing.
    """
    if path.suffix == ".md":
        typer.echo(f"  Formatting {path.name} with prettier...")
        subprocess.run(
            ["pnpm", "exec", "prettier", "--write", str(path)],
            check=True,
            capture_output=True,
        )


def _get_cogames_root() -> Path:
    """Get cogames root path (parent of scripts/)."""
    return Path(__file__).resolve().parent.parent


# region Misc notebook helpers.


def run_notebook(*, nb_path: Path) -> None:
    """Execute notebook in place."""
    typer.echo(f"  Executing {nb_path.name}...")
    result = subprocess.run(
        ["jupyter", "execute", str(nb_path), "--inplace"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        typer.echo(f"  Error: notebook execution failed: {result.stderr}", err=True)
        raise typer.Exit(1)
    typer.echo(f"  Executed {nb_path.name}")


def clean_notebook_metadata(*, nb_path: Path) -> None:
    """Strip metadata (execution counts, cell IDs, execution timestamps) but keep outputs.

    Also ensures accelerator is set to GPU for Colab.
    """
    typer.echo(f"  Cleaning metadata from {nb_path.name}...")
    nb = nbformat.read(nb_path, as_version=4)
    strip_output(
        nb,
        keep_output=True,
        keep_count=False,
        keep_id=False,
        extra_keys=["cell.metadata.execution"],
    )
    # Ensure GPU accelerator for Colab
    # See: https://github.com/mwouts/jupytext/pull/235#issuecomment-495010137
    nb.metadata["accelerator"] = "GPU"
    nbformat.write(nb, nb_path)
    typer.echo(f"  Cleaned metadata from {nb_path.name}")


# endregion
# region Convert nb -> md with nbconvert.


class _DirectivePreprocessor(Preprocessor):
    """Process # <<directive>> directives in code cells."""

    def preprocess_cell(self, cell, resources, index):
        del index  # unused

        # Handle <<colab-link>> placeholder in markdown cells
        if cell.cell_type == "markdown" and "<<colab-link>>" in cell.source:
            notebook_name = resources.get("notebook_name", "notebook")
            colab_url = f"https://colab.research.google.com/github/Metta-AI/metta/blob/main/packages/cogames/{notebook_name}.ipynb"
            cell.source = cell.source.replace("<<colab-link>>", colab_url)
            return cell, resources

        if cell.cell_type != "code":
            return cell, resources

        source = cell.source
        if not source.strip():
            return cell, resources

        lines = source.split("\n")
        first_line = lines[0].strip()

        if not (first_line.startswith("# <<") and ">>" in first_line):
            return cell, resources

        # Extract directive from "# <<directive>>" format
        directive = first_line[4 : first_line.index(">>")].strip()
        rest_source = "\n".join(lines[1:])

        if directive == "hide":
            # Mark cell for removal
            cell.source = ""
            cell.outputs = []
            cell.metadata["remove_cell"] = True

        elif directive == "hide-input":
            # Keep outputs, hide code using TagRemovePreprocessor
            cell.source = rest_source
            cell.metadata.setdefault("tags", []).append("remove_input")

        elif directive == "hide-output":
            # Keep code, hide outputs
            cell.source = rest_source
            cell.outputs = []

        elif directive == "collapse-input":
            # Will be handled in post-processing
            cell.source = rest_source
            cell.metadata["collapse_input"] = True

        elif directive == "collapse-output":
            # Will be handled in post-processing
            cell.source = rest_source
            cell.metadata["collapse_output"] = True

        return cell, resources

    def preprocess(self, nb, resources):
        # First pass: process directives
        nb, resources = super().preprocess(nb=nb, resources=resources)

        # Second pass: remove cells marked for removal
        nb.cells = [cell for cell in nb.cells if not cell.get("metadata", {}).get("remove_cell", False)]

        # Also remove empty code cells (from hide-input with no output)
        nb.cells = [
            cell for cell in nb.cells if not (cell.cell_type == "code" and not cell.source.strip() and not cell.outputs)
        ]

        return nb, resources


def _post_process_collapse(*, md: str, nb: nbformat.NotebookNode) -> str:
    """Wrap collapsed cells in <details> tags."""

    # Build list of (collapse_input, collapse_output) for each code cell that has visible code.
    # Skip cells with "remove_input" tag since their code block is removed from markdown.
    collapse_info = []
    for cell in nb.cells:
        if cell.cell_type == "code" and cell.source.strip():
            meta = cell.get("metadata", {})
            tags = meta.get("tags", [])
            # Skip cells whose input is removed (no code block in markdown)
            if "remove_input" in tags:
                continue
            collapse_info.append(
                (
                    meta.get("collapse_input", False),
                    meta.get("collapse_output", False),
                )
            )

    if not any(collapse_input or collapse_output for collapse_input, collapse_output in collapse_info):
        return md

    # Process markdown line by line
    # nbconvert outputs: ```python ... ``` for code, then indented lines for output
    lines = md.split("\n")
    result = []
    code_cell_idx = 0
    i = 0

    while i < len(lines):
        line = lines[i]

        # Detect start of code block
        if line.startswith("```python"):
            code_block_lines = [line]
            i += 1

            # Collect code block
            while i < len(lines) and not (lines[i].startswith("```") and len(lines[i].strip()) == 3):
                code_block_lines.append(lines[i])
                i += 1
            if i < len(lines):
                code_block_lines.append(lines[i])  # closing ```
                i += 1

            # Check for collapse_input
            collapse_input = False
            collapse_output = False
            if code_cell_idx < len(collapse_info):
                collapse_input, collapse_output = collapse_info[code_cell_idx]

            # Output code block (possibly wrapped)
            if collapse_input:
                result.append("<details>")
                result.append("<summary>Code</summary>")
                result.append("")
                result.extend(code_block_lines)
                result.append("")
                result.append("</details>")
            else:
                result.extend(code_block_lines)

            # Collect output (indented lines or empty lines between code and next content)
            output_lines = []
            while i < len(lines):
                # Output lines are typically indented with 4 spaces
                if lines[i].startswith("    ") or lines[i] == "":
                    output_lines.append(lines[i])
                    i += 1
                else:
                    break

            # Strip trailing empty lines from output
            while output_lines and output_lines[-1] == "":
                output_lines.pop()

            # Output the output (possibly wrapped)
            if output_lines:
                if collapse_output:
                    result.append("")
                    result.append("<details>")
                    result.append("<summary>Output</summary>")
                    result.append("")
                    result.extend(output_lines)
                    result.append("")
                    result.append("</details>")
                else:
                    result.extend(output_lines)

            result.append("")  # blank line after cell
            code_cell_idx += 1
        else:
            result.append(line)
            i += 1

    return "\n".join(result)


class NotebookResources(TypedDict):
    """Resources returned by nbconvert."""

    outputs: dict[str, bytes]
    output_files_dir: str


def _get_notebook_output(*, nb_path: Path) -> tuple[str, NotebookResources]:
    """Convert .ipynb to Markdown using nbconvert."""

    # This tells nbconvert where we'll write output files later, so it can reference them now.
    output_files_dir = f"{nb_path.stem}_files"

    exporter = MarkdownExporter()
    exporter.register_preprocessor(_DirectivePreprocessor, enabled=True)

    # Register TagRemovePreprocessor to properly hide input for # <<hide-input>> cells.
    # This removes the code block entirely rather than leaving an empty code block.
    tag_remove_preprocessor = TagRemovePreprocessor()
    tag_remove_preprocessor.remove_input_tags = {"remove_input"}
    exporter.register_preprocessor(tag_remove_preprocessor, enabled=True)

    nb = nbformat.read(nb_path, as_version=4)
    md, resources = exporter.from_notebook_node(
        nb=nb,
        resources={
            "output_files_dir": output_files_dir,
            "notebook_name": nb_path.stem,
        },
    )

    # Run preprocessor again on nb to set collapse metadata (nbconvert modifies a copy internally).
    _DirectivePreprocessor().preprocess(nb=nb, resources={})
    md = _post_process_collapse(md=md, nb=nb)

    return md, resources


def _write_notebook_output(*, to_dir: Path, name: str, md: str, resources: NotebookResources) -> None:
    """Write notebook output to the given directory."""

    # Write resources (images, etc.)
    # Note: filename keys already include the subdirectory (e.g., "test_files/output_0_0.png")
    output_files = resources["outputs"]
    output_files_dir = resources["output_files_dir"]
    if len(output_files) > 0:
        files_dir = to_dir / output_files_dir
        files_dir.mkdir(exist_ok=True)
        for filename, data in output_files.items():
            (to_dir / filename).write_bytes(data)

    # Write markdown.
    output_path = to_dir / f"{name}.md"
    output_path.write_text(md)


def convert_nb_to_md(*, nb_path: Path, should_rerun: bool) -> None:
    """Export a notebook to markdown in the same directory."""

    if should_rerun:
        run_notebook(nb_path=nb_path)

    md, resources = _get_notebook_output(nb_path=nb_path)

    _write_notebook_output(to_dir=nb_path.parent, name=nb_path.stem, md=md, resources=resources)

    md_path = nb_path.with_suffix(".md")
    _format_file(md_path)

    clean_notebook_metadata(nb_path=nb_path)


# endregion
# region Convert nb <> py with jupytext.


def _confirm_overwrite_if_newer(*, source: Path, target: Path) -> bool:
    """If target is newer than source, prompt for confirmation. Return True to proceed."""
    if not source.exists():
        typer.echo(f"Error: source file {source} does not exist", err=True)
        raise typer.Exit(1)

    if target.exists() and target.stat().st_mtime > source.stat().st_mtime:
        return typer.confirm(f"{target.name} is newer than {source.name}. Overwrite?")

    return True


def sync_nb_to_py(*, nb_path: Path, py_path: Path) -> None:
    """Convert .ipynb to .py percent format using jupytext."""
    if not _confirm_overwrite_if_newer(source=nb_path, target=py_path):
        typer.echo("  Aborting entire operation", err=True)
        raise typer.Exit(1)

    nb = jupytext.read(nb_path)
    jupytext.write(nb, py_path, fmt="py:percent")
    _format_file(py_path)


def sync_py_to_nb(*, py_path: Path, nb_path: Path, should_rerun: bool) -> None:
    """Convert .py to .ipynb using jupytext, optionally execute."""
    if not _confirm_overwrite_if_newer(source=py_path, target=nb_path):
        typer.echo("  Aborting entire operation", err=True)
        raise typer.Exit(1)

    nb = jupytext.read(py_path)
    jupytext.write(nb, nb_path)

    if should_rerun:
        run_notebook(nb_path=nb_path)

    clean_notebook_metadata(nb_path=nb_path)


# endregion
# region Three way nb, py, md sync.


def _get_stem_paths(cogames_root_path: Path) -> list[Path]:
    """Get all notebook stem paths (README + tutorials/*)."""
    stem_paths: list[Path] = []

    # README at root
    readme_stem = cogames_root_path / "README"
    stem_paths.append(readme_stem)

    # Tutorials directory
    tutorials_dir = cogames_root_path / "tutorials"
    if tutorials_dir.exists():
        stem_paths.extend(
            sorted({path.with_suffix("") for pattern in ["*.ipynb", "*.py"] for path in tutorials_dir.glob(pattern)})
        )

    return stem_paths


def _sync_nb_with_py(
    *, py_path: Path, nb_path: Path, should_rerun: bool, overwrite_py: bool, overwrite_nb: bool
) -> bool:
    """Sync .py/.ipynb with each other based on mtime. Returns whether notebook was re-run.

    Args:
        py_path: Path to .py file
        nb_path: Path to .ipynb file
        should_rerun: Whether to re-run notebook after syncing py->nb
        overwrite_py: If True, allow nb→py sync without prompting
        overwrite_nb: If True, allow py→nb sync without prompting
    """

    if py_path.exists() and nb_path.exists():
        # Check if content is already equal (no sync needed)
        if _py_nb_content_equal(py_path=py_path, nb_path=nb_path):
            typer.echo(f"  {py_path.name} and {nb_path.name} are already in sync")
            return False

        # Determine which file is newer (source)
        if py_path.stat().st_mtime > nb_path.stat().st_mtime:
            source, target = py_path, nb_path
            sync_direction = "py_to_nb"
            should_skip_prompt = overwrite_nb
        else:
            source, target = nb_path, py_path
            sync_direction = "nb_to_py"
            should_skip_prompt = overwrite_py

        # Prompt user unless appropriate --overwrite-* flag is set
        if not should_skip_prompt:
            if not typer.confirm(f"Sync {source.name} → {target.name}?", default=False):
                typer.echo(f"  Skipping {source.stem}")
                return False

        # Perform sync
        if sync_direction == "py_to_nb":
            typer.echo(f"  {py_path.name} is newer, syncing to .ipynb...")
            sync_py_to_nb(py_path=py_path, nb_path=nb_path, should_rerun=should_rerun)
            typer.echo(f"  Synced {py_path.name} → {nb_path.name}")
            # Touch source so it stays "newer"
            py_path.touch()
            return should_rerun
        else:
            typer.echo(f"  {nb_path.name} is newer, syncing to .py...")
            sync_nb_to_py(nb_path=nb_path, py_path=py_path)
            typer.echo(f"  Synced {nb_path.name} → {py_path.name}")
            # Touch source so it stays "newer"
            nb_path.touch()
            return False

    elif py_path.exists():
        typer.echo(f"  Only {py_path.name} exists, creating .ipynb...")
        sync_py_to_nb(py_path=py_path, nb_path=nb_path, should_rerun=should_rerun)
        typer.echo(f"  Created {nb_path.name}")
        # Touch the original file (not the created one)
        py_path.touch()
        return should_rerun

    elif nb_path.exists():
        typer.echo(f"  Only {nb_path.name} exists, creating .py...")
        sync_nb_to_py(nb_path=nb_path, py_path=py_path)
        typer.echo(f"  Created {py_path.name}")
        # Touch the original file (not the created one)
        nb_path.touch()
        return False

    else:
        typer.echo(f"  Error: neither {py_path.name} nor {nb_path.name} exist", err=True)
        raise typer.Exit(1)


def sync_nb_with_py_and_convert_to_md(
    *, stem_path: Path, should_rerun: bool, overwrite_py: bool, overwrite_nb: bool
) -> None:
    """Sync .py/.ipynb with each other based on mtime, then export to .md."""
    py_path = stem_path.with_suffix(".py")
    nb_path = stem_path.with_suffix(".ipynb")

    did_rerun = _sync_nb_with_py(
        py_path=py_path,
        nb_path=nb_path,
        should_rerun=should_rerun,
        overwrite_py=overwrite_py,
        overwrite_nb=overwrite_nb,
    )

    typer.echo(f"  Exporting {nb_path.name} to markdown...")
    should_rerun_again = should_rerun and not did_rerun
    convert_nb_to_md(nb_path=nb_path, should_rerun=should_rerun_again)
    typer.echo(f"  Exported {nb_path.name} → {nb_path.stem}.md")


def _files_equal(path1: str | Path, path2: str | Path, /) -> bool:
    """Check if two files have identical content."""
    return Path(path1).read_bytes() == Path(path2).read_bytes()


def _py_nb_content_equal(*, py_path: Path, nb_path: Path) -> bool:
    """Check if .py and .ipynb have equivalent content (ignoring outputs)."""
    with tempfile.NamedTemporaryFile(suffix=".py", delete=False) as tmp:
        tmp_py = Path(tmp.name)
    try:
        # Convert current .ipynb to .py and compare with existing .py
        nb = jupytext.read(nb_path)
        jupytext.write(nb, tmp_py, fmt="py:percent")
        return _files_equal(py_path, tmp_py)
    finally:
        tmp_py.unlink(missing_ok=True)


def _check_stem_in_sync(*, stem_path: Path, should_rerun: bool) -> list[str]:
    """Check if .py, .ipynb, .md for a stem are in sync. Returns list of errors."""
    errors: list[str] = []
    py_path = stem_path.with_suffix(".py")
    nb_path = stem_path.with_suffix(".ipynb")
    md_path = stem_path.with_suffix(".md")

    # All three files must exist
    if not py_path.exists():
        errors.append(f"{py_path.name} is missing")
    if not md_path.exists():
        errors.append(f"{md_path.name} is missing")
    if not nb_path.exists():
        errors.append(f"{nb_path.name} is missing")
        return errors  # Can't check further without .ipynb

    # Work with a temp copy of the notebook to avoid modifying original
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_nb_path = Path(tmpdir) / nb_path.name
        shutil.copy(nb_path, tmp_nb_path)

        # Optionally re-run the notebook (in original working dir so paths work)
        if should_rerun:
            typer.echo(f"  Re-running {nb_path.name}...")
            result = subprocess.run(
                ["jupyter", "execute", str(tmp_nb_path), "--inplace"],
                cwd=nb_path.parent,  # Use original working dir for relative paths
                capture_output=True,
                text=True,
            )
            if result.returncode != 0:
                errors.append(f"{nb_path.name} failed to execute: {result.stderr}")
                return errors

        # Convert temp .ipynb -> temp .py, compare with existing .py
        if py_path.exists():
            tmp_py_path = Path(tmpdir) / py_path.name
            sync_nb_to_py(nb_path=tmp_nb_path, py_path=tmp_py_path)
            if not _files_equal(tmp_py_path, py_path):
                errors.append(f"{py_path.name} doesn't match {nb_path.name}")

        # Convert temp .ipynb -> temp .md, compare with existing .md
        if md_path.exists():
            md_content, _ = _get_notebook_output(nb_path=tmp_nb_path)
            tmp_md_path = Path(tmpdir) / md_path.name
            tmp_md_path.write_text(md_content)
            _format_file(tmp_md_path)  # Format with prettier before comparing
            if not _files_equal(tmp_md_path, md_path):
                errors.append(f"{md_path.name} doesn't match {nb_path.name}")

    return errors


# endregion
# region Define Typer commands.


@app.command()
def nb_to_md(
    nb_path: Annotated[Path, typer.Argument(help="Path to .ipynb file")],
    skip_rerun: Annotated[bool, typer.Option("--skip-rerun", help="Skip re-running notebook")] = False,
):
    """Convert .ipynb to .md (reruns notebook by default to update outputs)."""

    if not nb_path.exists():
        typer.echo(f"Error: {nb_path} not found", err=True)
        raise typer.Exit(1)
    if nb_path.suffix != ".ipynb":
        typer.echo(f"Error: expected .ipynb file, got {nb_path.suffix}", err=True)
        raise typer.Exit(1)

    typer.echo(f"Exporting {nb_path.name}...")
    convert_nb_to_md(nb_path=nb_path, should_rerun=not skip_rerun)


@app.command()
def nb_to_py(
    nb_path: Annotated[Path, typer.Argument(help="Path to .ipynb file")],
):
    """Convert notebook to .py percent format (strips outputs, keeps code)."""

    if not nb_path.exists():
        typer.echo(f"Error: {nb_path} not found", err=True)
        raise typer.Exit(1)
    if nb_path.suffix != ".ipynb":
        typer.echo(f"Error: expected .ipynb file, got {nb_path.suffix}", err=True)
        raise typer.Exit(1)

    py_path = nb_path.with_suffix(".py")
    typer.echo(f"Converting {nb_path.name} to .py...")
    sync_nb_to_py(nb_path=nb_path, py_path=py_path)
    typer.echo(f"Created {py_path.name}")


@app.command()
def py_to_nb(
    py_path: Annotated[Path, typer.Argument(help="Path to .py file")],
    skip_rerun: Annotated[bool, typer.Option("--skip-rerun", help="Skip re-running notebook")] = False,
):
    """Convert .py percent format to .ipynb (runs notebook by default to populate outputs)."""

    if not py_path.exists():
        typer.echo(f"Error: {py_path} not found", err=True)
        raise typer.Exit(1)
    if py_path.suffix != ".py":
        typer.echo(f"Error: expected .py file, got {py_path.suffix}", err=True)
        raise typer.Exit(1)

    nb_path = py_path.with_suffix(".ipynb")
    typer.echo(f"Converting {py_path.name} to .ipynb...")
    sync_py_to_nb(py_path=py_path, nb_path=nb_path, should_rerun=not skip_rerun)
    typer.echo(f"Created {nb_path.name}")


@app.command()
def check(
    skip_rerun: Annotated[bool, typer.Option("--skip-rerun", help="Skip re-running notebooks")] = False,
    root: Annotated[Path | None, typer.Option("--root", hidden=True, help="Override root path (for testing)")] = None,
):
    """Verify that .py, .ipynb, and .md files are all in sync (without modifying files)."""
    cogames_root_path = root or _get_cogames_root()
    stem_paths = _get_stem_paths(cogames_root_path)
    should_rerun = not skip_rerun

    typer.echo(f"Checking {len(stem_paths)} notebook(s)...")

    errors: list[str] = []
    for stem_path in stem_paths:
        stem_errors = _check_stem_in_sync(stem_path=stem_path, should_rerun=should_rerun)
        errors.extend(stem_errors)

    if errors:
        typer.echo("\nNotebook documentation is out of sync!", err=True)
        for error in errors:
            typer.echo(f"  {error}", err=True)
        typer.echo("\nTo fix: run 'python scripts/export_docs.py all'", err=True)
        raise typer.Exit(1)

    typer.echo("All notebooks are in sync!")


@app.command()
def all(
    skip_rerun: Annotated[bool, typer.Option("--skip-rerun", help="Skip re-running notebooks")] = False,
    overwrite_py: Annotated[
        bool, typer.Option("--overwrite-py", help="Allow overwriting .py without prompting")
    ] = False,
    overwrite_nb: Annotated[
        bool, typer.Option("--overwrite-nb", help="Allow overwriting .ipynb without prompting")
    ] = False,
    root: Annotated[Path | None, typer.Option("--root", hidden=True, help="Override root path (for testing)")] = None,
):
    """Resyncs README and tutorials/ .py/.ipynb files with each other and exports to markdown."""
    cogames_root_path = root or _get_cogames_root()
    stem_paths = _get_stem_paths(cogames_root_path)
    should_rerun = not skip_rerun

    typer.echo(f"Found {len(stem_paths)} notebook(s) to process")

    for stem_path in stem_paths:
        stem_path_relative = stem_path.relative_to(cogames_root_path)
        typer.echo(f"Processing {stem_path_relative}...")
        sync_nb_with_py_and_convert_to_md(
            stem_path=stem_path, should_rerun=should_rerun, overwrite_py=overwrite_py, overwrite_nb=overwrite_nb
        )

    typer.echo(f"Done! Processed {len(stem_paths)} notebook(s)")


if __name__ == "__main__":
    app()

# endregion
