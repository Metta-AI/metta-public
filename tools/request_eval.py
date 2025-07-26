#!/usr/bin/env python3
"""Request evaluation script."""

import argparse
import sys
from typing import List, Optional

from pydantic import BaseModel


class EvalRequest(BaseModel):
    """Evaluation request configuration."""
    
    evals: List[str]
    policies: Optional[List[str]] = None
    stats_server_uri: str


def main():
    """Main function to handle evaluation requests."""
    parser = argparse.ArgumentParser(
        description="Request evaluation with specified configurations",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )

    parser.add_argument(
        "--eval",
        action="append",
        dest="evals",
        required=True,
        help="Evaluation config path. Can be specified multiple times for multiple evaluations.",
    )

    parser.add_argument(
        "--policy",
        action="append",
        dest="policies",
        help="Policy string. Can be specified multiple times for multiple policies.",
    )

    parser.add_argument(
        "--stats-server-uri",
        type=str,
        default="http://localhost:8080",  # You can fill in the appropriate default
        help="URI for the stats server",
    )

    args = parser.parse_args()

    # Process the arguments
    print(f"Evaluation configs: {args.evals}")
    print(f"Policies: {args.policies}")
    print(f"Stats server URI: {args.stats_server_uri}")

    # TODO: Add your evaluation logic here
    for eval_config in args.evals:
        print(f"Processing evaluation: {eval_config}")

    if args.policies:
        for policy in args.policies:
            print(f"Processing policy: {policy}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
