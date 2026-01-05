"""CLI helpers for displaying leaderboard data."""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any, Optional

import httpx
import typer
from rich import box
from rich.table import Table

from cogames.cli.base import console
from cogames.cli.login import DEFAULT_COGAMES_SERVER, CoGamesAuthenticator
from cogames.cli.submit import DEFAULT_SUBMIT_SERVER


def parse_policy_identifier(identifier: str) -> tuple[str, int | None]:
    """Parse 'name' or 'name:v3' into (name, version).

    Accepts formats:
    - 'my-policy' -> ('my-policy', None) - latest version
    - 'my-policy:v3' -> ('my-policy', 3) - specific version
    - 'my-policy:3' -> ('my-policy', 3) - specific version
    """
    if ":" in identifier:
        name, version_str = identifier.rsplit(":", 1)
        version_str = version_str.lstrip("v")
        try:
            version = int(version_str)
        except ValueError:
            raise ValueError(f"Invalid version format: {identifier}") from None
        return name, version
    return identifier, None


def lookup_policy_version_id(
    server: str,
    token: str,
    name: str,
    version: int | None,
) -> uuid.UUID | None:
    """Look up a policy version ID by name and optional version."""
    try:
        params = {"name": name}
        if version is not None:
            params["version"] = str(version)

        response = httpx.get(
            f"{server}/stats/policies/my-versions/lookup",
            params=params,
            headers={"X-Auth-Token": token},
            timeout=30.0,
        )
        if response.status_code == 200:
            data = response.json()
            return uuid.UUID(data["id"])
        elif response.status_code == 404:
            return None
        else:
            console.print(f"[red]Lookup failed with status {response.status_code}[/red]")
            console.print(f"[dim]{response.text}[/dim]")
            return None
    except Exception as exc:
        console.print(f"[red]Lookup failed:[/red] {exc}")
        return None


def submit_to_season(
    server: str,
    token: str,
    season: str,
    policy_version_id: uuid.UUID,
) -> list[str] | None:
    """Submit a policy version to a tournament season. Returns list of pool names on success."""
    try:
        response = httpx.post(
            f"{server}/tournament/seasons/{season}/submit",
            json={"policy_version_id": str(policy_version_id)},
            headers={"X-Auth-Token": token},
            timeout=60.0,
        )
        if response.status_code == 200:
            data = response.json()
            return data.get("pools", [])
        elif response.status_code == 404:
            console.print(f"[red]Season '{season}' not found[/red]")
            return None
        else:
            console.print(f"[red]Submit failed with status {response.status_code}[/red]")
            console.print(f"[dim]{response.text}[/dim]")
            return None
    except Exception as exc:
        console.print(f"[red]Submit failed:[/red] {exc}")
        return None


def _format_timestamp(value: Optional[str]) -> str:
    """Format ISO timestamps for CLI output."""
    if not value:
        return "—"
    normalized = value
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        timestamp = datetime.fromisoformat(normalized)
    except ValueError:
        return value

    if timestamp.tzinfo is not None:
        timestamp = timestamp.astimezone()
    return timestamp.strftime("%Y-%m-%d %H:%M")


def _format_score(value: Any) -> str:
    """Format numeric scores for display."""
    if isinstance(value, (int, float)):
        return f"{float(value):.2f}"
    return "—"


def _load_token(login_server: str) -> str | None:
    authenticator = CoGamesAuthenticator()
    if not authenticator.has_saved_token(login_server):
        console.print("[red]Error:[/red] Not authenticated.")
        console.print("Please run: [cyan]cogames login[/cyan]")
        return None

    token = authenticator.load_token(login_server)
    if not token:
        console.print(f"[red]Error:[/red] Token not found for {login_server}")
        return None
    return token


def _fetch_leaderboard(server: str, path: str, token: str) -> dict[str, Any]:
    try:
        response = httpx.get(
            f"{server}{path}",
            headers={"X-Auth-Token": token},
            timeout=30.0,
        )
    except httpx.HTTPError as exc:
        console.print(f"[red]Failed to reach {server}:[/red] {exc}")
        raise typer.Exit(1) from exc

    if response.status_code != 200:
        console.print(f"[red]Request failed with status {response.status_code}[/red]")
        console.print(f"[dim]{response.text}[/dim]")
        raise typer.Exit(1)

    return response.json()


def _render_table(title: str, entries: list[dict[str, Any]]) -> None:
    table = Table(title=title, box=box.SIMPLE_HEAVY, show_lines=False, pad_edge=False)
    table.add_column("Policy", style="bold cyan")
    table.add_column("Created", style="green")
    table.add_column("Avg Score", justify="right")
    table.add_column("Version ID", style="dim")

    for entry in entries:
        policy_version = entry.get("policy_version", {})
        policy_label = f"{policy_version.get('name', '?')}.{policy_version.get('version', '?')}"
        created_at = policy_version.get("policy_created_at") or policy_version.get("created_at")
        table.add_row(
            policy_label,
            _format_timestamp(created_at),
            _format_score(entry.get("avg_score")),
            str(policy_version.get("id", "—")),
        )

        scores = entry.get("scores") or {}
        for sim_name, score_value in sorted(scores.items()):
            pretty_name = sim_name.split(":", 1)[-1] if ":" in sim_name else sim_name
            table.add_row(f"    {pretty_name}", "", _format_score(score_value), "")

    console.print(table)


def submissions_cmd(
    policy_name: Optional[str] = typer.Argument(
        None,
        help="Policy name to filter (e.g., 'my-policy' or 'my-policy:v3')",
    ),
    season: Optional[str] = typer.Option(
        None,
        "--season",
        help="Filter by tournament season",
    ),
    login_server: str = typer.Option(
        DEFAULT_COGAMES_SERVER,
        "--login-server",
        help="Login/authentication server URL",
    ),
    server: str = typer.Option(
        DEFAULT_SUBMIT_SERVER,
        "--server",
        "-s",
        help="Observatory API base URL",
    ),
    json_output: bool = typer.Option(
        False,
        "--json",
        help="Print the raw JSON response instead of a table",
    ),
) -> None:
    """Show your uploaded policies and tournament submissions.

    Examples:
      cogames submissions                    # All uploads
      cogames submissions --season beta      # Submissions in beta season
      cogames submissions my-policy          # Info on a specific policy
    """
    token = _load_token(login_server)
    if not token:
        return

    if season:
        _show_season_submissions(server, token, season, policy_name, json_output)
    else:
        _show_all_uploads(server, token, policy_name, json_output)


def _show_all_uploads(
    server: str,
    token: str,
    policy_name: Optional[str],
    json_output: bool,
) -> None:
    """Show all uploaded policies."""
    try:
        response = httpx.get(
            f"{server}/stats/policies/my-versions",
            headers={"X-Auth-Token": token},
            timeout=30.0,
        )
    except httpx.HTTPError as exc:
        console.print(f"[red]Failed to reach {server}:[/red] {exc}")
        raise typer.Exit(1) from exc

    if response.status_code != 200:
        console.print(f"[red]Request failed with status {response.status_code}[/red]")
        console.print(f"[dim]{response.text}[/dim]")
        raise typer.Exit(1)

    data = response.json()
    entries = data.get("entries", [])

    if policy_name:
        name, version = parse_policy_identifier(policy_name)
        if version:
            entries = [e for e in entries if e.get("name") == name and e.get("version") == version]
        else:
            entries = [e for e in entries if e.get("name") == name]

    if json_output:
        console.print(json.dumps(entries, indent=2))
        return

    if not entries:
        if policy_name:
            console.print(f"[yellow]No uploads found matching '{policy_name}'.[/yellow]")
        else:
            console.print("[yellow]No uploads found.[/yellow]")
        return

    table = Table(title="Your Uploaded Policies", box=box.SIMPLE_HEAVY, show_lines=False, pad_edge=False)
    table.add_column("Policy", style="bold cyan")
    table.add_column("Version", justify="right")
    table.add_column("Uploaded", style="green")
    table.add_column("ID", style="dim")

    for entry in entries:
        table.add_row(
            entry.get("name", "?"),
            str(entry.get("version", "?")),
            _format_timestamp(entry.get("created_at")),
            str(entry.get("id", "—")),
        )

    console.print(table)


def _show_season_submissions(
    server: str,
    token: str,
    season: str,
    policy_name: Optional[str],
    json_output: bool,
) -> None:
    """Show submissions for a specific season."""
    try:
        response = httpx.get(
            f"{server}/tournament/seasons/{season}/policies",
            headers={"X-Auth-Token": token},
            timeout=30.0,
        )
    except httpx.HTTPError as exc:
        console.print(f"[red]Failed to reach {server}:[/red] {exc}")
        raise typer.Exit(1) from exc

    if response.status_code == 404:
        console.print(f"[red]Season '{season}' not found[/red]")
        raise typer.Exit(1)

    if response.status_code != 200:
        console.print(f"[red]Request failed with status {response.status_code}[/red]")
        console.print(f"[dim]{response.text}[/dim]")
        raise typer.Exit(1)

    entries = response.json()

    if policy_name:
        name, version = parse_policy_identifier(policy_name)
        if version:
            entries = [
                e
                for e in entries
                if e.get("policy", {}).get("name") == name and e.get("policy", {}).get("version") == version
            ]
        else:
            entries = [e for e in entries if e.get("policy", {}).get("name") == name]

    if json_output:
        console.print(json.dumps(entries, indent=2))
        return

    if not entries:
        if policy_name:
            console.print(f"[yellow]No submissions found for '{policy_name}' in season '{season}'.[/yellow]")
        else:
            console.print(f"[yellow]No submissions found in season '{season}'.[/yellow]")
        return

    table = Table(title=f"Submissions in '{season}'", box=box.SIMPLE_HEAVY, show_lines=False, pad_edge=False)
    table.add_column("Policy", style="bold cyan")
    table.add_column("Version", justify="right")
    table.add_column("Pools", style="white")
    table.add_column("Matches", justify="right")
    table.add_column("Entered", style="green")

    for entry in entries:
        policy = entry.get("policy", {})
        pools = entry.get("pools", [])
        pool_names = [p.get("pool_name", "?") for p in pools]
        total_matches = sum(p.get("completed", 0) + p.get("failed", 0) + p.get("pending", 0) for p in pools)
        table.add_row(
            policy.get("name", "?"),
            str(policy.get("version", "?")),
            ", ".join(pool_names) if pool_names else "—",
            str(total_matches),
            _format_timestamp(entry.get("entered_at")),
        )

    console.print(table)


def leaderboard_cmd(
    season: str = typer.Option(
        ...,
        "--season",
        help="Tournament season name (required)",
    ),
    login_server: str = typer.Option(
        DEFAULT_COGAMES_SERVER,
        "--login-server",
        help="Login/authentication server URL",
    ),
    server: str = typer.Option(
        DEFAULT_SUBMIT_SERVER,
        "--server",
        "-s",
        help="Observatory API base URL",
    ),
    json_output: bool = typer.Option(
        False,
        "--json",
        help="Print the raw JSON response instead of a table",
    ),
) -> None:
    """Display the tournament leaderboard for a season.

    Example:
      cogames leaderboard --season beta
    """
    token = _load_token(login_server)
    if not token:
        return

    try:
        response = httpx.get(
            f"{server}/tournament/seasons/{season}/leaderboard",
            headers={"X-Auth-Token": token},
            timeout=30.0,
        )
    except httpx.HTTPError as exc:
        console.print(f"[red]Failed to reach {server}:[/red] {exc}")
        raise typer.Exit(1) from exc

    if response.status_code == 404:
        console.print(f"[red]Season '{season}' not found[/red]")
        raise typer.Exit(1)

    if response.status_code != 200:
        console.print(f"[red]Request failed with status {response.status_code}[/red]")
        console.print(f"[dim]{response.text}[/dim]")
        raise typer.Exit(1)

    entries = response.json()

    if json_output:
        console.print(json.dumps(entries, indent=2))
        return

    if not entries:
        console.print(f"[yellow]No leaderboard entries for season '{season}'.[/yellow]")
        return

    table = Table(title=f"Leaderboard: {season}", box=box.SIMPLE_HEAVY, show_lines=False, pad_edge=False)
    table.add_column("Rank", justify="right", style="bold")
    table.add_column("Policy", style="bold cyan")
    table.add_column("Version", justify="right")
    table.add_column("Score", justify="right", style="green")
    table.add_column("Matches", justify="right")

    for entry in entries:
        policy = entry.get("policy", {})
        table.add_row(
            str(entry.get("rank", "?")),
            policy.get("name", "?"),
            str(policy.get("version", "?")),
            _format_score(entry.get("score")),
            str(entry.get("matches", 0)),
        )

    console.print(table)


def seasons_cmd(
    login_server: str = typer.Option(
        DEFAULT_COGAMES_SERVER,
        "--login-server",
        help="Login/authentication server URL",
    ),
    server: str = typer.Option(
        DEFAULT_SUBMIT_SERVER,
        "--server",
        "-s",
        help="Observatory API base URL",
    ),
    json_output: bool = typer.Option(
        False,
        "--json",
        help="Print the raw JSON response instead of a table",
    ),
) -> None:
    """List available tournament seasons."""
    token = _load_token(login_server)
    if not token:
        return

    try:
        response = httpx.get(
            f"{server}/tournament/seasons",
            headers={"X-Auth-Token": token},
            timeout=30.0,
        )
    except httpx.HTTPError as exc:
        console.print(f"[red]Failed to reach {server}:[/red] {exc}")
        raise typer.Exit(1) from exc

    if response.status_code != 200:
        console.print(f"[red]Request failed with status {response.status_code}[/red]")
        console.print(f"[dim]{response.text}[/dim]")
        raise typer.Exit(1)

    seasons = response.json()

    if json_output:
        console.print(json.dumps(seasons, indent=2))
        return

    if not seasons:
        console.print("[yellow]No seasons found.[/yellow]")
        return

    table = Table(title="Tournament Seasons", box=box.SIMPLE_HEAVY, show_lines=False, pad_edge=False)
    table.add_column("Season", style="bold cyan")
    table.add_column("Description", style="white")
    table.add_column("Pools", style="dim")

    for season in seasons:
        name = season.get("name", "?")
        desc = season.get("description", {})
        summary = desc.get("summary", "") if isinstance(desc, dict) else ""
        pools = season.get("pools", [])
        pools_str = ", ".join(pools) if pools else "—"
        table.add_row(name, summary, pools_str)

    console.print(table)
