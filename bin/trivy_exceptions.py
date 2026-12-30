#!/usr/bin/env python3
"""Validate and render structured Trivy vulnerability exceptions.

Every exception in `security/trivy-exceptions.json` must declare:
  - `id`: CVE-YYYY-NNNN... or GHSA-xxxx-xxxx-xxxx
  - `owner`: named owner responsible for reviewing/retiring the exception
  - `justification`: plain explanation of why the exception is accepted/mitigated
  - `expires`: YYYY-MM-DD ISO date (must not be expired)
  - optional `images`: list of scoped CEDAR image names (or `["*"]` / omitted for all)
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path
import re
import sys


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REGISTRY = REPO_ROOT / "security" / "trivy-exceptions.json"

VULN_ID_RE = re.compile(
    r"^(?:CVE-\d{4}-\d{4,}|GHSA-[0-9a-z]{4}-[0-9a-z]{4}-[0-9a-z]{4})$"
)
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
PLACEHOLDER_OWNERS = {"tbd", "todo", "unknown", "none", "unassigned", "n/a", "na"}
ALLOWED_FIELDS = {"id", "owner", "justification", "expires", "images"}


class TrivyExceptionError(ValueError):
    """Raised when the vulnerability exception registry is malformed or expired."""


def parse_iso_date(value: str, label: str = "date") -> dt.date:
    if not isinstance(value, str) or not ISO_DATE_RE.fullmatch(value):
        raise TrivyExceptionError(f"{label} must be an ISO YYYY-MM-DD date, got {value!r}")
    try:
        return dt.date.fromisoformat(value)
    except ValueError as exc:
        raise TrivyExceptionError(f"{label} is not a valid calendar date: {value!r}") from exc


def validate_registry(
    data: dict,
    *,
    today: dt.date | None = None,
    known_images: set[str] | None = None,
) -> list[dict]:
    """Validate the registry dictionary and return normalized active exceptions."""
    reference_date = today or dt.datetime.now(dt.timezone.utc).date()
    if not isinstance(data, dict):
        raise TrivyExceptionError("Trivy exception registry must be a JSON object")
    if data.get("schemaVersion") != 1:
        raise TrivyExceptionError(
            f"Unsupported schemaVersion: {data.get('schemaVersion')!r} (expected 1)"
        )
    entries = data.get("exceptions")
    if not isinstance(entries, list):
        raise TrivyExceptionError("'exceptions' must be a JSON array")

    errors: list[str] = []
    seen: set[tuple[str, tuple[str, ...]]] = set()
    validated: list[dict] = []

    for idx, entry in enumerate(entries):
        prefix = f"exceptions[{idx}]"
        if not isinstance(entry, dict):
            errors.append(f"{prefix}: entry must be a JSON object")
            continue

        unknown = sorted(set(entry) - ALLOWED_FIELDS)
        if unknown:
            errors.append(f"{prefix}: unexpected field(s): {', '.join(unknown)}")

        vuln_id = entry.get("id")
        if not isinstance(vuln_id, str) or not VULN_ID_RE.fullmatch(vuln_id.strip()):
            errors.append(
                f"{prefix}: 'id' must be a valid CVE-YYYY-NNNN or GHSA-xxxx-xxxx-xxxx identifier"
            )
            vuln_id_norm = ""
        else:
            vuln_id_norm = vuln_id.strip()

        owner = entry.get("owner")
        if not isinstance(owner, str) or not owner.strip():
            errors.append(f"{prefix} ({vuln_id_norm or 'unknown'}): 'owner' is required")
            owner_norm = ""
        elif owner.strip().lower() in PLACEHOLDER_OWNERS:
            errors.append(
                f"{prefix} ({vuln_id_norm or 'unknown'}): 'owner' must name a real owner, not {owner!r}"
            )
            owner_norm = ""
        else:
            owner_norm = owner.strip()

        justification = entry.get("justification")
        if not isinstance(justification, str) or len(justification.strip()) < 10:
            errors.append(
                f"{prefix} ({vuln_id_norm or 'unknown'}): 'justification' must be at least 10 characters"
            )
            justification_norm = ""
        else:
            justification_norm = justification.strip()

        expires_raw = entry.get("expires")
        expires_str = ""
        try:
            expires_date = parse_iso_date(expires_raw, f"{prefix}.expires")
            expires_str = expires_date.isoformat()
            if expires_date < reference_date:
                errors.append(
                    f"{prefix} ({vuln_id_norm or 'unknown'}): exception expired on {expires_str} "
                    f"(today is {reference_date.isoformat()})"
                )
        except TrivyExceptionError as exc:
            errors.append(str(exc))

        images_raw = entry.get("images")
        images_norm: list[str]
        if images_raw is None:
            images_norm = ["*"]
        elif not isinstance(images_raw, list) or not images_raw or not all(
            isinstance(item, str) and item.strip() for item in images_raw
        ):
            errors.append(
                f"{prefix} ({vuln_id_norm or 'unknown'}): 'images' must be a non-empty list of image names"
            )
            images_norm = []
        else:
            images_norm = [item.strip() for item in images_raw]
            if known_images is not None:
                invalid_images = [
                    img for img in images_norm if img != "*" and img not in known_images
                ]
                if invalid_images:
                    errors.append(
                        f"{prefix} ({vuln_id_norm or 'unknown'}): unknown image(s): {', '.join(invalid_images)}"
                    )

        key = (vuln_id_norm, tuple(sorted(images_norm)))
        if vuln_id_norm and key in seen:
            errors.append(
                f"{prefix} ({vuln_id_norm}): duplicate exception for scope {list(key[1])}"
            )
        seen.add(key)

        validated.append(
            {
                "id": vuln_id_norm,
                "owner": owner_norm,
                "justification": justification_norm,
                "expires": expires_str,
                "images": images_norm,
            }
        )

    if errors:
        raise TrivyExceptionError("Invalid Trivy exception registry:\n- " + "\n- ".join(errors))

    return validated


def load_and_validate(
    path: Path = DEFAULT_REGISTRY,
    *,
    today: dt.date | None = None,
    known_images: set[str] | None = None,
) -> list[dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise TrivyExceptionError(f"Could not read {path}: {exc}") from exc
    return validate_registry(data, today=today, known_images=known_images)


def render_trivyignore(exceptions: list[dict], *, image: str | None = None) -> str:
    """Render an effective `.trivyignore` file for a specific image (or all)."""
    lines = [
        "# Generated from security/trivy-exceptions.json — do not edit by hand.",
    ]
    matched = []
    for entry in exceptions:
        scope = entry.get("images") or ["*"]
        if image is None or "*" in scope or image in scope:
            matched.append(entry)

    if not matched:
        lines.append("# No active vulnerability exceptions.")
        return "\n".join(lines) + "\n"

    for entry in matched:
        scope_text = ",".join(entry["images"])
        lines.append(
            f"# owner={entry['owner']} expires={entry['expires']} scope={scope_text} "
            f"justification={entry['justification']}"
        )
        lines.append(entry["id"])
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    for name in ("validate", "render"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--file", type=Path, default=DEFAULT_REGISTRY)
        cmd.add_argument("--today", help="Override reference date (YYYY-MM-DD)")
        if name == "render":
            cmd.add_argument("--image", help="Filter exceptions applicable to this image")
            cmd.add_argument("--output", type=Path, help="Write .trivyignore to this path")

    args = parser.parse_args(argv)
    today = parse_iso_date(args.today, "--today") if args.today else None

    try:
        active = load_and_validate(args.file, today=today)
    except TrivyExceptionError as exc:
        sys.stderr.write(f"{exc}\n")
        return 1

    if args.command == "validate":
        print(f"OK: {len(active)} active Trivy exception(s) validated in {args.file}")
        return 0

    rendered = render_trivyignore(active, image=args.image)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
