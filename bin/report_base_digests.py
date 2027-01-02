#!/usr/bin/env python3
"""Parse all CEDAR Dockerfiles and report resolved external base-image digests.

Reads `bin/cedar-images-base.sh` and every Dockerfile in `CEDAR_DOCKER_IMAGES`,
extracts every external `FROM` reference (excluding `scratch`, internal build
stages, and `${CEDAR_IMAGE_PREFIX}/cedar-*` bases), resolves each unique remote
manifest-list/index digest via `docker buildx imagetools inspect`, compares it
against the pinned digest, and emits JSON and Markdown reports attributing every
image to its exact base digest(s).
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys


REPO_ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = REPO_ROOT / "bin" / "cedar-images-base.sh"

DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
EXPORT_RE = re.compile(r"^export ([A-Z0-9_]+)=(.+)$", re.MULTILINE)
ARRAY_RE = re.compile(r"CEDAR_DOCKER_IMAGES=\((.*?)\)", re.DOTALL)
ARG_RE = re.compile(r"^\s*ARG\s+([A-Za-z_][A-Za-z0-9_]*)(?:=(.*))?$", re.IGNORECASE)
FROM_RE = re.compile(
    r"^\s*FROM\s+(?:--platform=\S+\s+)?(\S+)(?:\s+AS\s+([A-Za-z0-9._-]+))?\s*$",
    re.IGNORECASE,
)
VAR_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}|\$([A-Za-z_][A-Za-z0-9_]*)")


@dataclass(frozen=True)
class BaseReference:
    image: str
    line_number: int
    raw_ref: str
    expanded_ref: str
    tag_ref: str
    pinned_digest: str | None
    stage: str | None
    kind: str  # "external", "cedar", "stage", "scratch"


def load_manifest(manifest_path: Path = MANIFEST_PATH) -> tuple[list[str], dict[str, str]]:
    """Return (ordered image list, exported variables) from bin/cedar-images-base.sh."""
    text = manifest_path.read_text(encoding="utf-8")
    variables: dict[str, str] = {}
    for name, raw_value in EXPORT_RE.findall(text):
        value = raw_value.strip()
        if (value.startswith('"') and value.endswith('"')) or (
            value.startswith("'") and value.endswith("'")
        ):
            value = value[1:-1]
        if "${" not in value:
            variables[name] = value
    variables.setdefault("CEDAR_IMAGE_PREFIX", "metadatacenter")
    variables.setdefault("CEDAR_BASE_IMAGE_PREFIX", variables["CEDAR_IMAGE_PREFIX"])
    variables.setdefault("CEDAR_DOCKER_VERSION", variables.get("IMAGE_VERSION", ""))

    array_match = ARRAY_RE.search(text)
    if not array_match:
        raise ValueError(f"CEDAR_DOCKER_IMAGES array not found in {manifest_path}")
    images = re.findall(r'"([^"]+)"', array_match.group(1))
    return images, variables


def expand_vars(value: str, variables: dict[str, str]) -> str:
    """Expand ${VAR}, ${VAR:-default}, and $VAR using variables."""
    def replace(match: re.Match[str]) -> str:
        name = match.group(1) or match.group(3)
        default = match.group(2)
        if name in variables and variables[name] != "":
            return variables[name]
        if default is not None:
            return default
        return match.group(0)

    return VAR_RE.sub(replace, value)


def parse_dockerfile_bases(
    image: str,
    dockerfile_path: Path,
    manifest_vars: dict[str, str],
) -> list[BaseReference]:
    """Extract all FROM references from a Dockerfile with variable expansion."""
    args_scope = dict(manifest_vars)
    stages: set[str] = set()
    references: list[BaseReference] = []

    for line_number, line in enumerate(
        dockerfile_path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        arg_match = ARG_RE.match(stripped)
        if arg_match:
            name, default = arg_match.group(1), arg_match.group(2)
            if default is not None and name not in args_scope:
                args_scope[name] = expand_vars(default.strip().strip('"').strip("'"), args_scope)
            continue

        from_match = FROM_RE.match(stripped)
        if not from_match:
            continue

        raw_ref = from_match.group(1)
        stage = from_match.group(2)
        expanded = expand_vars(raw_ref, args_scope)

        if expanded.lower() == "scratch":
            kind = "scratch"
            tag_ref = "scratch"
            pinned_digest = None
        elif expanded in stages:
            kind = "stage"
            tag_ref = expanded
            pinned_digest = None
        elif raw_ref.startswith("${CEDAR_IMAGE_PREFIX}/cedar-") or "/cedar-" in expanded.split(":", 1)[0]:
            kind = "cedar"
            tag_ref = expanded.split("@", 1)[0]
            pinned_digest = expanded.split("@", 1)[1] if "@" in expanded else None
        else:
            kind = "external"
            if "@" in expanded:
                tag_ref, pinned_digest = expanded.split("@", 1)
            else:
                tag_ref, pinned_digest = expanded, None

        references.append(
            BaseReference(
                image=image,
                line_number=line_number,
                raw_ref=raw_ref,
                expanded_ref=expanded,
                tag_ref=tag_ref,
                pinned_digest=pinned_digest,
                stage=stage,
                kind=kind,
            )
        )
        if stage:
            stages.add(stage)

    return references


def inspect_remote_reference(tag_ref: str, *, timeout: int = 60) -> dict:
    """Resolve a remote image tag via `docker buildx imagetools inspect --raw`."""
    try:
        raw_result = subprocess.run(
            ["docker", "buildx", "imagetools", "inspect", "--raw", tag_ref],
            text=True,
            capture_output=True,
            check=False,
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "error": str(exc)}

    if raw_result.returncode != 0:
        err = (raw_result.stderr or raw_result.stdout or "imagetools inspect failed").strip()
        return {"ok": False, "error": err}

    raw_bytes = raw_result.stdout.encode("utf-8")
    resolved_digest = "sha256:" + hashlib.sha256(raw_bytes).hexdigest()
    media_type = ""
    platforms: list[str] = []
    try:
        payload = json.loads(raw_result.stdout)
        media_type = str(payload.get("mediaType") or "")
        manifests = payload.get("manifests")
        if isinstance(manifests, list):
            seen: set[str] = set()
            for entry in manifests:
                if not isinstance(entry, dict):
                    continue
                plat = entry.get("platform") or {}
                os_name = plat.get("os")
                arch = plat.get("architecture")
                if not os_name or not arch or os_name == "unknown" or arch == "unknown":
                    continue
                label = f"{os_name}/{arch}"
                if label not in seen:
                    seen.add(label)
                    platforms.append(label)
    except json.JSONDecodeError:
        pass

    return {
        "ok": True,
        "resolvedDigest": resolved_digest,
        "mediaType": media_type,
        "platforms": sorted(platforms),
    }


def build_report(
    repo_root: Path = REPO_ROOT,
    manifest_path: Path | None = None,
    *,
    resolve: bool = True,
    inspector=inspect_remote_reference,
) -> dict:
    """Build the complete base-digest attribution report for all images."""
    effective_manifest = manifest_path or (repo_root / "bin" / "cedar-images-base.sh")
    images, manifest_vars = load_manifest(effective_manifest)

    all_refs: list[BaseReference] = []
    image_entries: list[dict] = []
    unique_external_tags: list[str] = []
    tag_pins: dict[str, set[str | None]] = {}

    for image in images:
        dockerfile = repo_root / image / "Dockerfile"
        refs = parse_dockerfile_bases(image, dockerfile, manifest_vars)
        all_refs.extend(refs)
        external_refs = [ref for ref in refs if ref.kind == "external"]
        internal_refs = [ref for ref in refs if ref.kind == "cedar"]
        for ref in external_refs:
            if ref.tag_ref not in tag_pins:
                unique_external_tags.append(ref.tag_ref)
                tag_pins[ref.tag_ref] = set()
            tag_pins[ref.tag_ref].add(ref.pinned_digest)

        image_entries.append(
            {
                "image": image,
                "dockerfile": f"{image}/Dockerfile",
                "cedarBases": [ref.tag_ref for ref in internal_refs],
                "externalBases": [
                    {
                        "line": ref.line_number,
                        "stage": ref.stage,
                        "raw": ref.raw_ref,
                        "tag": ref.tag_ref,
                        "pinnedDigest": ref.pinned_digest,
                    }
                    for ref in external_refs
                ],
            }
        )

    remote_by_tag: dict[str, dict] = {}
    if resolve:
        for tag_ref in unique_external_tags:
            remote_by_tag[tag_ref] = inspector(tag_ref)

    external_summary: list[dict] = []
    counts = {"matched": 0, "drifted": 0, "unpinned": 0, "error": 0, "unchecked": 0}

    for tag_ref in unique_external_tags:
        pinned_values = sorted(p for p in tag_pins[tag_ref] if p is not None)
        has_unpinned = None in tag_pins[tag_ref]
        pinned_digest = pinned_values[0] if len(pinned_values) == 1 and not has_unpinned else None
        used_by = sorted({ref.image for ref in all_refs if ref.kind == "external" and ref.tag_ref == tag_ref})

        if not resolve:
            status = "unpinned" if (has_unpinned or not pinned_values) else "unchecked"
            resolved_digest = None
            platforms: list[str] = []
            media_type = ""
            error = None
        else:
            info = remote_by_tag[tag_ref]
            if not info.get("ok"):
                status = "error"
                resolved_digest = None
                platforms = []
                media_type = ""
                error = info.get("error", "unknown resolution error")
            else:
                resolved_digest = info["resolvedDigest"]
                platforms = info.get("platforms", [])
                media_type = info.get("mediaType", "")
                error = None
                if has_unpinned or not pinned_values:
                    status = "unpinned"
                elif len(pinned_values) == 1 and pinned_values[0] == resolved_digest:
                    status = "matched"
                else:
                    status = "drifted"

        counts[status] += 1
        external_summary.append(
            {
                "tag": tag_ref,
                "pinnedDigest": pinned_digest,
                "pinnedDigests": pinned_values,
                "resolvedDigest": resolved_digest,
                "mediaType": media_type,
                "platforms": platforms,
                "status": status,
                "error": error,
                "usedBy": used_by,
            }
        )

    external_by_tag = {item["tag"]: item for item in external_summary}
    for entry in image_entries:
        for base in entry["externalBases"]:
            summary = external_by_tag[base["tag"]]
            base["resolvedDigest"] = summary["resolvedDigest"]
            base["platforms"] = summary["platforms"]
            base["status"] = summary["status"]
            if summary["error"]:
                base["error"] = summary["error"]

    return {
        "schemaVersion": 1,
        "generatedAt": dt.datetime.now(dt.timezone.utc).isoformat(),
        "imageVersion": manifest_vars.get("IMAGE_VERSION", ""),
        "imageCount": len(images),
        "externalBaseCount": len(external_summary),
        "summary": counts,
        "externalBases": external_summary,
        "images": image_entries,
    }


def _short_digest(digest: str | None) -> str:
    if not digest:
        return "—"
    if digest.startswith("sha256:") and len(digest) > 19:
        return f"`{digest[:19]}…`"
    return f"`{digest}`"


def render_markdown(report: dict) -> str:
    """Render a concise GitHub-flavored Markdown report."""
    summary = report["summary"]
    lines = [
        "# CEDAR Docker Base Image Digest Report",
        "",
        f"- **Generated:** `{report['generatedAt']}`",
        f"- **Images analyzed:** {report['imageCount']}",
        f"- **Unique external base images:** {report['externalBaseCount']}",
        (
            f"- **Status counts:** matched={summary['matched']}, "
            f"drifted={summary['drifted']}, unpinned={summary['unpinned']}, "
            f"error={summary['error']}, unchecked={summary['unchecked']}"
        ),
        "",
        "## External Base Images",
        "",
        "| Base Image Tag | Status | Pinned Digest | Resolved Digest | Platforms | Used By |",
        "| --- | --- | --- | --- | --- | ---: |",
    ]
    for item in report["externalBases"]:
        platforms = ", ".join(item["platforms"]) if item["platforms"] else "—"
        status = item["status"]
        if item.get("error"):
            status = f"{status} ({item['error'][:60]})"
        lines.append(
            f"| `{item['tag']}` | {status} | {_short_digest(item['pinnedDigest'])} "
            f"| {_short_digest(item['resolvedDigest'])} | {platforms} | {len(item['usedBy'])} |"
        )

    lines.extend(
        [
            "",
            "## Per-Image Attribution (All Images)",
            "",
            "| Image | Internal CEDAR Base | External Base Tag(s) | Resolved Digest(s) |",
            "| --- | --- | --- | --- |",
        ]
    )
    for entry in report["images"]:
        cedar_bases = ", ".join(f"`{b}`" for b in entry["cedarBases"]) or "—"
        ext_tags = ", ".join(f"`{b['tag']}`" for b in entry["externalBases"]) or "—"
        ext_digests = (
            ", ".join(_short_digest(b.get("resolvedDigest") or b.get("pinnedDigest")) for b in entry["externalBases"])
            or "—"
        )
        lines.append(f"| `{entry['image']}` | {cedar_bases} | {ext_tags} | {ext_digests} |")

    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT)
    parser.add_argument("--no-resolve", action="store_true", help="Skip remote registry resolution")
    parser.add_argument("--json-out", type=Path, help="Write JSON report to this path")
    parser.add_argument("--markdown-out", type=Path, help="Write Markdown summary to this path")
    parser.add_argument(
        "--fail-on-error",
        action="store_true",
        help="Exit non-zero if any external base fails remote resolution or is unpinned",
    )
    parser.add_argument(
        "--fail-on-drift",
        action="store_true",
        help="Exit non-zero if any remote tag digest differs from the pinned digest",
    )
    args = parser.parse_args(argv)

    report = build_report(args.repo_root, resolve=not args.no_resolve)
    markdown = render_markdown(report)

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(markdown, encoding="utf-8")
    if not args.json_out and not args.markdown_out:
        sys.stdout.write(markdown)

    summary = report["summary"]
    if args.fail_on_error and (summary["error"] > 0 or summary["unpinned"] > 0):
        return 1
    if args.fail_on_drift and summary["drifted"] > 0:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
