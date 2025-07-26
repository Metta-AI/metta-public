#!/usr/bin/env python3
"""Request evaluation script."""

import argparse
import sys
from typing import List, Optional

from pydantic import BaseModel

from metta.setup.utils import info, step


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

    # Parse arguments into Pydantic model
    eval_request = EvalRequest(
        evals=args.evals,
        policies=args.policies,
        stats_server_uri=args.stats_server_uri,
    )

    print(f"Parsed request: {eval_request}")

    # TODO: Add your evaluation logic here
    for eval_config in eval_request.evals:
        print(f"Processing evaluation: {eval_config}")

    if eval_request.policies:
        for policy in eval_request.policies:
            print(f"Processing policy: {policy}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
