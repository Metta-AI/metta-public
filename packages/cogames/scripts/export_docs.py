#!/usr/bin/env python3
"""Export Jupyter notebooks to GFM markdown with directive support.

Uses nbconvert for robust output handling, with a custom preprocessor for directives.

Directives (first line of code cell):
  #| hide            - skip entire cell (code + output)
  #| hide-input      - skip code, show output only
  #| hide-output     - show code, skip output
  #| collapse-input  - wrap code in <details>
  #| collapse-output - wrap output in <details>

Tests for this file are in tests/test_export_docs.py in the cogames package.
"""

import subprocess
from pathlib import Path
from typing import Annotated, Optional, TypedDict

import typer
import nbformat
from nbconvert import MarkdownExporter
from nbconvert.preprocessors import Preprocessor, TagRemovePreprocessor
from nbstripout import strip_output

app = typer.Typer(help="Export Jupyter notebooks to GitHub-flavored markdown.")


# region Define directive preprocessor.

class DirectivePreprocessor(Preprocessor):
    """Process #| directives in code cells."""

    def preprocess_cell(self, cell, resources, index):
        del index  # unused
        if cell.cell_type != "code":
            return cell, resources

        source = cell.source
        if not source.strip():
            return cell, resources

        lines = source.split("\n")
        first_line = lines[0].strip()

        if not first_line.startswith("#|"):
            return cell, resources

        directive = first_line[2:].strip()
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
        nb.cells = [
            cell
            for cell in nb.cells
            if not cell.get("metadata", {}).get("remove_cell", False)
        ]

        # Also remove empty code cells (from hide-input with no output)
        nb.cells = [
            cell
            for cell in nb.cells
            if not (cell.cell_type == "code" and not cell.source.strip() and not cell.outputs)
        ]

        return nb, resources


def post_process_collapse(*, md: str, nb: nbformat.NotebookNode) -> str:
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
            collapse_info.append((
                meta.get("collapse_input", False),
                meta.get("collapse_output", False),
            ))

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

# endregion
# region Define export function.

def _run_notebook(*, nb_path: Path) -> None:
    """Execute notebook in place."""
    typer.echo(f"  Executing {nb_path.name}...")
    result = subprocess.run(
        ["jupyter", "execute", str(nb_path), "--inplace"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        typer.echo(f"  Warning: notebook execution failed: {result.stderr}", err=True)
        raise typer.Exit(1)
    typer.echo(f"  Done! Executed {nb_path.name}")


def _clean_notebook_metadata(*, nb_path: Path) -> None:
    """Strip metadata (execution counts, cell IDs) but keep outputs."""
    nb = nbformat.read(nb_path, as_version=4)
    strip_output(nb, keep_output=True, keep_count=False, keep_id=False)
    nbformat.write(nb, nb_path)
    typer.echo(f"  Cleaned metadata from {nb_path.name}")


class NotebookResources(TypedDict):
    """Resources returned by nbconvert."""
    outputs: dict[str, bytes]
    output_files_dir: str


def _get_notebook_output(*, nb_path: Path) -> tuple[str, NotebookResources]:
    """Convert .ipynb to Markdown using nbconvert."""

    # This tells nbconvert where we'll write output files later, so it can reference them now.
    output_files_dir = f"{nb_path.stem}_files"

    exporter = MarkdownExporter()
    exporter.register_preprocessor(DirectivePreprocessor, enabled=True)

    # Register TagRemovePreprocessor to properly hide input for #| hide-input cells.
    # This removes the code block entirely rather than leaving an empty code block.
    tag_remove_preprocessor = TagRemovePreprocessor()
    tag_remove_preprocessor.remove_input_tags = {"remove_input"}
    exporter.register_preprocessor(tag_remove_preprocessor, enabled=True)

    nb = nbformat.read(nb_path, as_version=4)
    md, resources = exporter.from_notebook_node(nb=nb, resources={
        "output_files_dir": output_files_dir,
    })

    # Run preprocessor again on nb to set collapse metadata (nbconvert modifies a copy internally).
    DirectivePreprocessor().preprocess(nb=nb, resources={})
    md = post_process_collapse(md=md, nb=nb)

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
    typer.echo(f"  Wrote to {output_path}")

def export_notebook(*, nb_path: Path, should_rerun: bool) -> None:
    """Export a single notebook to markdown in the same directory."""

    if should_rerun:
        _run_notebook(nb_path=nb_path)

    md, resources = _get_notebook_output(nb_path=nb_path)

    _write_notebook_output(
        to_dir=nb_path.parent,
        name=nb_path.stem,
        md=md,
        resources=resources
    )

    _clean_notebook_metadata(nb_path=nb_path)


# endregion
# region Define Typer app.

def _validate_rerun_flags(*, rerun: Optional[bool], skip_rerun: Optional[bool]) -> bool:
    """Validate that exactly one of --rerun or --skip-rerun was provided."""
    if rerun is None and skip_rerun is None:
        typer.echo("Error: must specify either --rerun or --skip-rerun", err=True)
        raise typer.Exit(1)
    if rerun is not None and skip_rerun is not None:
        typer.echo("Error: cannot specify both --rerun and --skip-rerun", err=True)
        raise typer.Exit(1)
    return rerun is True


@app.command()
def file(
    nb_path: Annotated[Path, typer.Argument(help="Path to .ipynb file")],
    rerun: Annotated[Optional[bool], typer.Option("--rerun", help="Re-run notebook before export")] = None,
    skip_rerun: Annotated[Optional[bool], typer.Option("--skip-rerun", help="Skip re-running notebook")] = None,
):
    """Export a single notebook to markdown."""

    if not nb_path.exists():
        typer.echo(f"Error: {nb_path} not found", err=True)
        raise typer.Exit(1)
    if nb_path.suffix != ".ipynb":
        typer.echo(f"Error: expected .ipynb file, got {nb_path.suffix}", err=True)
        raise typer.Exit(1)

    should_rerun = _validate_rerun_flags(rerun=rerun, skip_rerun=skip_rerun)

    typer.echo(f"Exporting {nb_path.name}...")
    export_notebook(nb_path=nb_path, should_rerun=should_rerun)
    typer.echo(f"Done! Exported {nb_path.name}")


@app.command()
def all(
    rerun: Annotated[Optional[bool], typer.Option("--rerun", help="Re-run notebooks before export")] = None,
    skip_rerun: Annotated[Optional[bool], typer.Option("--skip-rerun", help="Skip re-running notebooks")] = None,
):
    """Export README.ipynb and all notebooks in tutorials/ folder."""
    should_rerun = _validate_rerun_flags(rerun=rerun, skip_rerun=skip_rerun)

    cogames_root_path = Path(__file__).resolve().parent.parent
    nb_paths: list[Path] = []

    readme_nb_path = cogames_root_path / "README.ipynb"
    if readme_nb_path.exists():
        nb_paths.append(readme_nb_path)
    else:
        typer.echo(f"Warning: {readme_nb_path} not found, skipping", err=True)

    docs_dir_path = cogames_root_path / "tutorials"
    if docs_dir_path.exists():
        nb_paths.extend(sorted(docs_dir_path.glob("*.ipynb")))
    else:
        typer.echo(f"Warning: {docs_dir_path} not found, skipping", err=True)

    if len(nb_paths) == 0:
        typer.echo("No notebooks found to export", err=True)
        raise typer.Exit(1)

    typer.echo(f"Found {len(nb_paths)} notebook(s) to export")

    for nb_path in nb_paths:
        typer.echo(f"Exporting {nb_path.relative_to(cogames_root_path)}...")
        export_notebook(nb_path=nb_path, should_rerun=should_rerun)

    typer.echo(f"Done! Exported {len(nb_paths)} notebook(s)")


if __name__ == "__main__":
    app()

# endregion
