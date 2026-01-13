"""Policy URI parsing utilities.

Provides functions for parsing metta://policy/ URIs in various formats:
- metta://policy/<uuid>           (policy version by UUID)
- metta://policy/<name>           (latest version of named policy)
- metta://policy/<name>:latest    (latest version of named policy)
- metta://policy/<name>:v<N>      (specific version N of named policy)
"""

from __future__ import annotations

import re
from uuid import UUID

POLICY_URI_PREFIX = "metta://policy/"
POLICY_URI_UUID_PATTERN = re.compile(r"^metta://policy/([0-9a-fA-F-]{36})$")


def is_valid_uuid(s: str) -> bool:
    """Check if string is a valid UUID format (36 chars with dashes in right places)."""
    if len(s) != 36:
        return False
    if not (s[8] == "-" and s[13] == "-" and s[18] == "-" and s[23] == "-"):
        return False
    try:
        UUID(s)
        return True
    except ValueError:
        return False


def parse_uuid_strict(s: str) -> UUID:
    """Parse a UUID string, raising ValueError if invalid.

    Unlike is_valid_uuid, this raises if the format looks like a UUID but is invalid.
    """
    if len(s) != 36:
        raise ValueError(f"Invalid UUID length: {s}")
    if not (s[8] == "-" and s[13] == "-" and s[18] == "-" and s[23] == "-"):
        raise ValueError(f"Invalid UUID format: {s}")
    return UUID(s)


def parse_policy_identifier(identifier: str) -> tuple[str, int | None]:
    """Parse a policy identifier into (name, version).

    Args:
        identifier: Policy identifier without the metta://policy/ prefix

    Returns:
        Tuple of (policy_name, version) where version is None for latest

    Examples:
        >>> parse_policy_identifier("my-policy")
        ('my-policy', None)
        >>> parse_policy_identifier("my-policy:latest")
        ('my-policy', None)
        >>> parse_policy_identifier("my-policy:v3")
        ('my-policy', 3)
    """
    if identifier.endswith(":latest"):
        return identifier[:-7], None
    if ":v" in identifier:
        name, suffix = identifier.rsplit(":v", 1)
        if name and suffix.isdigit():
            return name, int(suffix)
    return identifier, None


def extract_uuid_from_policy_uri(uri: str) -> UUID | None:
    """Extract UUID from a metta://policy/<uuid> URI.

    Returns None if the URI is not in UUID format (e.g., name-based).
    """
    match = POLICY_URI_UUID_PATTERN.match(uri)
    if match:
        try:
            return UUID(match.group(1))
        except ValueError:
            return None
    return None


def parse_policy_uri(uri: str) -> tuple[UUID | None, str | None, int | None]:
    """Parse a policy URI into its components.

    Args:
        uri: A metta://policy/ URI

    Returns:
        Tuple of (uuid, name, version):
        - For UUID URIs: (uuid, None, None)
        - For name URIs: (None, name, version) where version may be None for latest

    Raises:
        ValueError: If the URI is not a valid metta://policy/ URI
    """
    if not uri.startswith(POLICY_URI_PREFIX):
        raise ValueError(f"Expected {POLICY_URI_PREFIX} URI, got: {uri}")

    identifier = uri[len(POLICY_URI_PREFIX) :]
    if not identifier:
        raise ValueError(f"Empty policy identifier in URI: {uri}")

    # Try UUID format first
    if is_valid_uuid(identifier):
        return UUID(identifier), None, None

    # Parse as name-based
    name, version = parse_policy_identifier(identifier)
    return None, name, version


def make_policy_uri(policy_version_id: UUID) -> str:
    """Create a canonical metta://policy/<uuid> URI."""
    return f"{POLICY_URI_PREFIX}{policy_version_id}"
