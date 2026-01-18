from __future__ import annotations

import json
import shlex
import subprocess
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Optional

import httpx
import typer
from dateutil import parser
from rich.console import Console
from rich.table import Table

from metta.common.util.constants import METTA_WANDB_ENTITY, METTA_WANDB_PROJECT

console = Console()

app = typer.Typer(
    help="Dispatch and monitor jobs across the Metta fleet.",
    no_args_is_help=True,
    rich_markup_mode="rich",
)


@dataclass(frozen=True)
class SmartPlugDevice:
    key: str
    label: str
    alias: Optional[str]
    device_id: str
    channel: int = 0


@dataclass(frozen=True)
class SmartPlugStatus:
    key: str
    label: str
    alias: Optional[str]
    online: Optional[bool]
    is_on: Optional[bool]
    apower: Optional[float]


@dataclass(frozen=True)
class HostStatus:
    host: str
    run_id: Optional[str]
    state: str
    last_updated_at: Optional[datetime]
    watts: Optional[float]
    run_url: Optional[str]


def _format_age(now: datetime, last_updated_at: Optional[datetime]) -> str:
    if last_updated_at is None:
        return "unknown"
    delta = now - last_updated_at
    seconds = max(int(delta.total_seconds()), 0)
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m"
    if seconds < 86400:
        return f"{seconds // 3600}h"
    return f"{seconds // 86400}d"


def _parse_run_timestamp(run_summary: dict, run: object) -> Optional[datetime]:
    timestamp = run_summary.get("_timestamp")
    if timestamp is not None:
        try:
            return datetime.fromtimestamp(float(timestamp), tz=timezone.utc)
        except (TypeError, ValueError):
            pass

    for attr in ("updated_at", "created_at"):
        value = getattr(run, attr, None)
        if isinstance(value, datetime):
            return value.astimezone(timezone.utc) if value.tzinfo else value.replace(tzinfo=timezone.utc)
        if isinstance(value, str):
            try:
                parsed = parser.parse(value)
                return parsed.astimezone(timezone.utc) if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
            except Exception:
                continue
    return None


def _extract_host_from_tags(tags: list[str]) -> Optional[str]:
    for tag in tags:
        if tag.startswith("host:"):
            return tag.split(":", 1)[1]
    return None


def _wandb_run_url(entity: str, project: str, run_id: str) -> str:
    return f"https://wandb.ai/{entity}/{project}/runs/{run_id}"


def _load_smart_plug_config(config_path: Path) -> tuple[str, str, list[SmartPlugDevice]]:
    payload = json.loads(config_path.read_text(encoding="utf-8"))
    if isinstance(payload, list):
        plugs = payload
        server_host = None
        auth_key = None
    elif isinstance(payload, dict):
        plugs = payload.get("plugs", [])
        server_host = payload.get("server_host")
        auth_key = payload.get("auth_key")
    else:
        raise ValueError("Smart plug config must be a list or object with 'plugs'")

    if not server_host or not auth_key:
        raise ValueError("Smart plug config missing server_host or auth_key")
    if not plugs:
        raise ValueError("Smart plug config has no plugs")

    devices: list[SmartPlugDevice] = []
    for item in plugs:
        devices.append(
            SmartPlugDevice(
                key=item["key"],
                label=item["label"],
                alias=item.get("alias"),
                device_id=item["device_id"],
                channel=item.get("channel", 0),
            )
        )
    return server_host, auth_key, devices


def _extract_switch_status(status: object, channel: int) -> Optional[dict]:
    if not isinstance(status, dict):
        return None
    switch_value = status.get(f"switch:{channel}", status.get("switch"))
    if isinstance(switch_value, list):
        return switch_value[channel] if 0 <= channel < len(switch_value) else None
    if isinstance(switch_value, dict):
        return switch_value
    return None


def _fetch_smart_plug_status(config_path: Path, keys: Optional[list[str]] = None) -> list[SmartPlugStatus]:
    server_host, auth_key, devices = _load_smart_plug_config(config_path)
    device_map = {device.key: device for device in devices}

    if keys is not None:
        unknown = [key for key in keys if key not in device_map]
        if unknown:
            raise ValueError(f"Unknown smart plug keys: {', '.join(unknown)}")
        devices = [device_map[key] for key in keys]

    payload = {"ids": [device.device_id for device in devices], "select": ["status"]}
    url = f"{server_host}/v2/devices/api/get?auth_key={auth_key}"

    with httpx.Client(timeout=15.0) as client:
        response = client.post(url, json=payload)
        response.raise_for_status()
        data = response.json() if response.content else []

    status_by_id = {
        item["id"]: item
        for item in data
        if isinstance(item, dict) and item.get("id")
    }

    results: list[SmartPlugStatus] = []
    for device in devices:
        raw = status_by_id.get(device.device_id, {})
        status = raw.get("status", {})
        switch_status = _extract_switch_status(status, device.channel)
        is_on = None
        apower = None
        if isinstance(switch_status, dict):
            is_on = switch_status.get("output")
            apower = switch_status.get("apower")
        results.append(
            SmartPlugStatus(
                key=device.key,
                label=device.label,
                alias=device.alias,
                online=raw.get("online"),
                is_on=is_on,
                apower=apower,
            )
        )
    return results


def _resolve_hosts(
    hosts: Optional[list[str]],
    config_path: Optional[Path],
    use_power: bool,
    smart_plug_status: Optional[list[SmartPlugStatus]],
    run_hosts: set[str],
) -> list[str]:
    if hosts:
        return sorted(set(hosts))
    if smart_plug_status:
        return sorted({item.label for item in smart_plug_status})
    if use_power and config_path:
        statuses = _fetch_smart_plug_status(config_path)
        return sorted({item.label for item in statuses})
    if run_hosts:
        return sorted(run_hosts)
    return []


def _format_ssh_target(host: str, ssh_user: Optional[str]) -> str:
    if "@" in host or not ssh_user:
        return host
    return f"{ssh_user}@{host}"


def _check_ssh(target: str, timeout_seconds: int) -> bool:
    cmd = [
        "ssh",
        "-o",
        "BatchMode=yes",
        "-o",
        f"ConnectTimeout={timeout_seconds}",
        target,
        "true",
    ]
    result = subprocess.run(cmd, check=False, capture_output=True, text=True)
    return result.returncode == 0


def _build_wandb_tags(host: str, recipe: str, job_id: str, extra_tags: Optional[list[str]]) -> list[str]:
    tags = [f"host:{host}", f"recipe:{recipe}", f"job:{job_id}"]
    if extra_tags:
        tags.extend(extra_tags)
    return tags


def _shell_path(path: str) -> str:
    if path.startswith("~"):
        return f"\"$HOME{path[1:]}\""
    return shlex.quote(path)


def _ensure_wandb_key() -> None:
    import wandb

    if not wandb.api.api_key:
        raise RuntimeError("WandB API key not found. Run 'metta install wandb' first.")


def _fetch_runs(entity: str, project: str, fetch_limit: int):
    import wandb

    api = wandb.Api(timeout=60)
    return api.runs(f"{entity}/{project}", order="-created_at", per_page=fetch_limit)


def _collect_host_runs(
    entity: str,
    project: str,
    hosts: Optional[list[str]],
    fetch_limit: int,
) -> tuple[dict[str, object], set[str]]:
    runs_by_host: dict[str, object] = {}
    run_hosts: set[str] = set()
    host_set = set(hosts) if hosts else None
    scanned = 0

    for run in _fetch_runs(entity, project, fetch_limit):
        scanned += 1
        tags = list(getattr(run, "tags", []) or [])
        host = _extract_host_from_tags(tags)
        if not host:
            continue
        run_hosts.add(host)
        if host_set is not None and host not in host_set:
            continue
        if host not in runs_by_host:
            runs_by_host[host] = run
        if host_set is not None and len(runs_by_host) >= len(host_set):
            break
        if scanned >= fetch_limit:
            break

    return runs_by_host, run_hosts


def _derive_status(
    run: Optional[object],
    stale_minutes: int,
    now: datetime,
) -> tuple[str, Optional[datetime]]:
    if run is None:
        return "no-run", None

    summary = getattr(run, "summary", {}) or {}
    last_updated_at = _parse_run_timestamp(summary, run)
    state = getattr(run, "state", None) or "unknown"
    if state == "running" and last_updated_at:
        if now - last_updated_at > timedelta(minutes=stale_minutes):
            return "stalled", last_updated_at
    return state, last_updated_at


@app.command(name="status")
def cmd_status(
    hosts: Annotated[
        Optional[list[str]],
        typer.Option("--host", "-H", help="Host to inspect (repeatable)."),
    ] = None,
    entity: Annotated[str, typer.Option("--entity", "-e", help="WandB entity")] = METTA_WANDB_ENTITY,
    project: Annotated[str, typer.Option("--project", "-p", help="WandB project")] = METTA_WANDB_PROJECT,
    fetch_limit: Annotated[int, typer.Option("--fetch-limit", help="Max runs to fetch from WandB")] = 200,
    stale_minutes: Annotated[int, typer.Option("--stale-min", help="Minutes without heartbeat to mark stalled")] = 20,
    power: Annotated[bool, typer.Option("--power", help="Include smart plug wattage")] = False,
    smart_plug_config: Annotated[
        Optional[Path],
        typer.Option(
            "--smart-plug-config",
            help="Path to smart_plugs.json (defaults to ~/.config/metta/smart_plugs.json)",
        ),
    ] = None,
    ssh_check: Annotated[bool, typer.Option("--ssh-check", help="Check SSH reachability")] = False,
    ssh_user: Annotated[Optional[str], typer.Option("--ssh-user", help="SSH user (default: metta)")] = "metta",
    json_output: Annotated[bool, typer.Option("--json", help="Emit JSON instead of table")] = False,
) -> None:
    _ensure_wandb_key()

    config_path = smart_plug_config or Path("~/.config/metta/smart_plugs.json").expanduser()
    smart_plug_status: Optional[list[SmartPlugStatus]] = None
    if power and config_path.exists():
        smart_plug_status = _fetch_smart_plug_status(config_path)
    elif power:
        console.print(f"Smart plug config not found: {config_path}")
        raise typer.Exit(1)

    runs_by_host, run_hosts = _collect_host_runs(entity, project, hosts, fetch_limit)
    resolved_hosts = _resolve_hosts(
        hosts,
        config_path if config_path.exists() else None,
        power,
        smart_plug_status,
        run_hosts,
    )

    if not resolved_hosts and not runs_by_host:
        console.print("No hosts found. Provide --host or ensure smart_plug_config exists.")
        raise typer.Exit(1)

    now = datetime.now(timezone.utc)
    power_by_label = {item.label: item for item in smart_plug_status or []}
    statuses: list[HostStatus] = []

    for host in resolved_hosts or sorted(runs_by_host.keys()):
        run = runs_by_host.get(host)
        state, last_updated_at = _derive_status(run, stale_minutes, now)
        watts = None
        if power_by_label:
            plug = power_by_label.get(host)
            watts = plug.apower if plug else None
        run_id = getattr(run, "id", None) if run else None
        run_url = _wandb_run_url(entity, project, run_id) if run_id else None
        statuses.append(
            HostStatus(
                host=host,
                run_id=run_id,
                state=state,
                last_updated_at=last_updated_at,
                watts=watts,
                run_url=run_url,
            )
        )

    if json_output:
        payload = []
        for status in statuses:
            payload.append(
                {
                    "host": status.host,
                    "run_id": status.run_id,
                    "state": status.state,
                    "last_updated_at": status.last_updated_at.isoformat() if status.last_updated_at else None,
                    "watts": status.watts,
                    "run_url": status.run_url,
                    "ssh_ok": _check_ssh(_format_ssh_target(status.host, ssh_user), 5)
                    if ssh_check
                    else None,
                }
            )
        console.print(json.dumps(payload, indent=2))
        return

    table = Table(title="Metta Fleet Status")
    table.add_column("Host", style="bold")
    table.add_column("Run", style="cyan")
    table.add_column("State")
    table.add_column("Last Update")
    if power:
        table.add_column("Watts")
    if ssh_check:
        table.add_column("SSH")

    for status in statuses:
        age = _format_age(now, status.last_updated_at)
        watts = f"{status.watts:.1f} W" if status.watts is not None else "—"
        row = [status.host, status.run_id or "—", status.state, age]
        if power:
            row.append(watts)
        if ssh_check:
            target = _format_ssh_target(status.host, ssh_user)
            row.append("ok" if _check_ssh(target, 5) else "no")
        table.add_row(*row)

    console.print(table)


@app.command(
    name="start",
    context_settings={"allow_extra_args": True, "ignore_unknown_options": True},
    help="Dispatch a run on a remote host via SSH.",
)
def cmd_start(
    ctx: typer.Context,
    host: Annotated[str, typer.Option("--host", "-H", help="Host to dispatch to")],
    recipe: Annotated[
        str,
        typer.Option("--recipe", "-r", help="Tool path (e.g., recipes.experiment.arena.train)"),
    ],
    run_id: Annotated[Optional[str], typer.Option("--run", help="Run id (optional)")] = None,
    group: Annotated[Optional[str], typer.Option("--group", help="WandB group")] = None,
    tag: Annotated[
        Optional[list[str]],
        typer.Option("--tag", help="Extra WandB tags (repeatable)"),
    ] = None,
    inject_tags: Annotated[
        bool, typer.Option("--wandb-tags/--no-wandb-tags", help="Inject WandB tags")
    ] = True,
    repo: Annotated[str, typer.Option("--repo", help="Repo path on remote host")] = "~/metta",
    ssh_user: Annotated[Optional[str], typer.Option("--ssh-user", help="SSH user (default: metta)")] = "metta",
    ssh_check: Annotated[
        bool,
        typer.Option("--ssh-check/--no-ssh-check", help="Check SSH before dispatch"),
    ] = True,
    detach: Annotated[
        bool,
        typer.Option("--detach/--no-detach", help="Run via nohup in background"),
    ] = True,
    log_dir: Annotated[str, typer.Option("--log-dir", help="Remote log directory")] = "~/metta_logs",
    dry_run: Annotated[bool, typer.Option("--dry-run", help="Print the command without executing")] = False,
) -> None:
    job_id = run_id or f"{host}-{uuid.uuid4().hex[:8]}"
    tags = _build_wandb_tags(host, recipe, job_id, tag) if inject_tags else []
    wandb_tags = json.dumps(tags) if inject_tags else None

    cmd_parts = ["uv", "run", "./tools/run.py", recipe]
    cmd_parts.extend(ctx.args)
    if run_id:
        cmd_parts.append(f"run={run_id}")
    if group:
        cmd_parts.append(f"wandb.group={group}")
    if wandb_tags is not None:
        cmd_parts.append(f"wandb.tags={wandb_tags}")

    remote_cmd = " ".join(shlex.quote(part) for part in cmd_parts)
    repo_path = _shell_path(repo)
    log_dir_path = _shell_path(log_dir)
    log_path = _shell_path(f"{log_dir.rstrip('/')}/fleet-{job_id}.log")

    if detach:
        remote_cmd = (
            f"mkdir -p {log_dir_path} && cd {repo_path} && "
            f"nohup {remote_cmd} > {log_path} 2>&1 &"
        )
    else:
        remote_cmd = f"cd {repo_path} && {remote_cmd}"

    ssh_target = _format_ssh_target(host, ssh_user)
    if ssh_check and not _check_ssh(ssh_target, 5):
        console.print(f"SSH check failed for {ssh_target}")
        raise typer.Exit(1)

    remote_shell_cmd = f"bash -lc {shlex.quote(remote_cmd)}"
    cmd = ["ssh", ssh_target, remote_shell_cmd]
    if dry_run:
        console.print(" ".join(shlex.quote(part) for part in cmd))
        return

    result = subprocess.run(cmd, check=False)
    if result.returncode != 0:
        raise typer.Exit(result.returncode)

    console.print(f"Dispatched {job_id} on {host}")


@app.command(name="stop")
def cmd_stop(
    run_id: Annotated[Optional[str], typer.Option("--run", help="WandB run id")] = None,
    host: Annotated[Optional[str], typer.Option("--host", help="Host name")] = None,
    entity: Annotated[str, typer.Option("--entity", "-e", help="WandB entity")] = METTA_WANDB_ENTITY,
    project: Annotated[str, typer.Option("--project", "-p", help="WandB project")] = METTA_WANDB_PROJECT,
    fetch_limit: Annotated[int, typer.Option("--fetch-limit", help="Max runs to fetch from WandB")] = 200,
) -> None:
    _ensure_wandb_key()

    if not run_id and not host:
        console.print("Provide --run or --host.")
        raise typer.Exit(1)

    if not run_id and host:
        runs_by_host, _ = _collect_host_runs(entity, project, [host], fetch_limit)
        run = runs_by_host.get(host)
        run_id = getattr(run, "id", None) if run else None
        if not run_id:
            console.print(f"No run found for host {host}")
            raise typer.Exit(1)

    import wandb

    api = wandb.Api(timeout=60)
    run = api.run(f"{entity}/{project}/{run_id}")
    tags = list(getattr(run, "tags", []) or [])
    if "abort" not in tags:
        tags.append("abort")
        run.tags = tags
        run.update()

    console.print(f"Abort tag added to {entity}/{project}/{run_id}")


@app.command(name="power-cycle")
def cmd_power_cycle(
    host: Annotated[str, typer.Option("--host", "-H", help="Host to power cycle")],
    wait_seconds: Annotated[
        int, typer.Option("--wait", help="Seconds to wait before turning back on")
    ] = 60,
    smart_plug_config: Annotated[
        Optional[Path],
        typer.Option(
            "--smart-plug-config",
            help="Path to smart_plugs.json (defaults to ~/.config/metta/smart_plugs.json)",
        ),
    ] = None,
) -> None:
    config_path = smart_plug_config or Path("~/.config/metta/smart_plugs.json").expanduser()
    if not config_path.exists():
        console.print(f"Smart plug config not found: {config_path}")
        raise typer.Exit(1)

    _, _, devices = _load_smart_plug_config(config_path)
    device = next((item for item in devices if item.label == host), None)
    if device is None:
        console.print(f"No smart plug found for host {host}")
        raise typer.Exit(1)

    console.print(f"Turning {host} off...")
    _set_power(config_path, device.key, False)
    console.print(f"Waiting {wait_seconds}s...")
    time_end = time.monotonic() + wait_seconds
    while time.monotonic() < time_end:
        time.sleep(1)
    console.print(f"Turning {host} on...")
    _set_power(config_path, device.key, True)


def _set_power(config_path: Path, key: str, on: bool) -> None:
    server_host, auth_key, devices = _load_smart_plug_config(config_path)
    device_map = {device.key: device for device in devices}
    device = device_map.get(key)
    if device is None:
        raise ValueError(f"Unknown smart plug key: {key}")

    payload: dict[str, object] = {"id": device.device_id, "on": on, "channel": device.channel}
    url = f"{server_host}/v2/devices/api/set/switch?auth_key={auth_key}"
    with httpx.Client(timeout=15.0) as client:
        response = client.post(url, json=payload)
        response.raise_for_status()
