#!/usr/bin/env -S uv run

import json
import subprocess
import sys

import sky


def get_aws_sandbox_instances():
    """Get all running sandbox instances from AWS."""
    result = subprocess.run(
        [
            "aws",
            "ec2",
            "describe-instances",
            "--filters",
            "Name=tag:Name,Values=sky-*-sandbox-*",
            "Name=instance-state-name,Values=running,pending,stopping,stopped",
            "--query",
            "Reservations[].Instances[].[InstanceId,Tags[?Key==`Name`].Value|[0],State.Name,PublicIpAddress,LaunchTime]",
            "--output",
            "json",
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        print(f"Error querying AWS: {result.stderr}", file=sys.stderr)
        return []
    return json.loads(result.stdout)


def extract_cluster_name(instance_name: str) -> str | None:
    """Extract SkyPilot cluster name from AWS instance name.

    AWS name format: sky-{cluster_name}-{hash}-head
    Example: sky-nishadsingh-sandbox-1-8e3a94f7-head -> nishadsingh-sandbox-1
    """
    if not instance_name or not instance_name.startswith("sky-"):
        return None
    parts = instance_name[4:]  # Remove 'sky-' prefix
    if parts.endswith("-head"):
        parts = parts[:-5]  # Remove '-head' suffix
    # Remove the hash suffix (last segment after final dash, if it looks like a hash)
    segments = parts.rsplit("-", 1)
    if len(segments) == 2 and len(segments[1]) == 8 and all(c in "0123456789abcdef" for c in segments[1]):
        return segments[0]
    return parts


def get_skypilot_clusters() -> set[str]:
    """Get all cluster names tracked by SkyPilot."""
    try:
        request_id = sky.status()
        clusters = sky.get(request_id)
        return {c["name"] for c in clusters}
    except Exception as e:
        print(f"Warning: Could not query SkyPilot API: {e}", file=sys.stderr)
        return set()


def main():
    print("Checking for orphaned SkyPilot sandboxes...\n")

    aws_instances = get_aws_sandbox_instances()
    if not aws_instances:
        print("No sandbox instances found in AWS.")
        return

    skypilot_clusters = get_skypilot_clusters()
    print(f"SkyPilot is tracking {len(skypilot_clusters)} cluster(s)")
    print(f"AWS has {len(aws_instances)} sandbox instance(s)\n")

    orphaned = []
    tracked = []

    for instance in aws_instances:
        instance_id, name, state, ip, launch_time = instance
        cluster_name = extract_cluster_name(name)

        if cluster_name and cluster_name in skypilot_clusters:
            tracked.append((instance_id, name, state, ip, cluster_name))
        else:
            orphaned.append((instance_id, name, state, ip, launch_time, cluster_name))

    if tracked:
        print(f"Tracked instances ({len(tracked)}):")
        for _instance_id, _name, state, ip, cluster_name in tracked:
            print(f"  {cluster_name}: {state} ({ip or 'no IP'})")

    if orphaned:
        print(f"\nORPHANED instances ({len(orphaned)}):")
        print("-" * 80)
        for instance_id, name, state, ip, launch_time, cluster_name in orphaned:
            print(f"  Instance:     {instance_id}")
            print(f"  Name:         {name}")
            print(f"  Cluster:      {cluster_name or 'unknown'}")
            print(f"  State:        {state}")
            print(f"  IP:           {ip or 'none'}")
            print(f"  Launched:     {launch_time}")
            print(f"  Terminate:    aws ec2 terminate-instances --instance-ids {instance_id}")
            print()

        print("-" * 80)
        print("\nTo terminate all orphaned instances:")
        instance_ids = " ".join(i[0] for i in orphaned)
        print(f"  aws ec2 terminate-instances --instance-ids {instance_ids}")
    else:
        print("\nNo orphaned instances found.")


if __name__ == "__main__":
    main()
