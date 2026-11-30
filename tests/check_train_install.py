#!/usr/bin/env python3
"""Install the newest train's frontend packages as a frontend image's train build does.

This repository's CI builds the frontend images only from released packages, which carry no
shrinkwrap, so it never takes the branch a train takes: `npm ci` from the package's
npm-shrinkwrap.json with NPM_CONFIG_STRICT_ALLOW_SCRIPTS set. A lock that the image's Node refused,
and an install script that strict mode refused, both reached a train before anything saw them.

This reads the newest completed npm train from the build-trains state, and for each frontend package
that carries a shrinkwrap runs that same install in the image's Node container. Nexus removes a
train's packages three days after upload; a package already removed is reported and skipped, since
no image can be built from it either.

    check_train_install.py [--package NAME]...
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

STATE = "https://raw.githubusercontent.com/metadatacenter/cedar-development/build-trains/"
ROOT = Path(__file__).resolve().parents[1]


def read(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=120) as response:
        return response.read()


def node_version() -> str:
    for line in (ROOT / "bin" / "cedar-images-base.sh").read_text().splitlines():
        if line.startswith("export NODE_VERSION="):
            return line.split("=", 1)[1].strip()
    raise SystemExit("bin/cedar-images-base.sh names no NODE_VERSION")


def install(package: dict, registry: str, node: str) -> bool:
    identity = f"{package['name']}@{package['version']}"
    try:
        content = read(package["tarball"])
    except urllib.error.HTTPError as error:
        if error.code == 404:
            print(f"SKIP {identity}: Nexus no longer holds it")
            return True
        raise
    if package.get("tarballSha256") and hashlib.sha256(content).hexdigest() != package["tarballSha256"]:
        print(f"FAIL {identity}: the tarball differs from the one the train verified")
        return False
    with tempfile.TemporaryDirectory() as directory:
        with tarfile.open(fileobj=__import__("io").BytesIO(content)) as archive:
            archive.extractall(directory, filter="data")
        source = Path(directory) / "package"
        if not (source / "npm-shrinkwrap.json").is_file():
            print(f"FAIL {identity}: the train package has no npm-shrinkwrap.json")
            return False
        # The image's own steps, in the image's Node: the scope registry, then npm ci under strict
        # scripts, which NPM_CONFIG_STRICT_ALLOW_SCRIPTS in the Dockerfile sets.
        result = subprocess.run([
            # As the invoking user, so the files npm writes can be removed afterwards: on a Linux
            # runner a root container left a node_modules the runner could not delete.
            "docker", "run", "--rm", "--user", f"{os.getuid()}:{os.getgid()}", "-e", "HOME=/tmp",
            "-v", f"{source}:/app", "-w", "/app",
            "-e", "NPM_CONFIG_STRICT_ALLOW_SCRIPTS=true", f"node:{node}-slim",
            "sh", "-c", f'npm config set @org.metadatacenter:registry "{registry}" && npm ci --no-audit --no-fund',
        ], check=False)
        print(f"{'PASS' if result.returncode == 0 else 'FAIL'} {identity}")
        return result.returncode == 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--package", action="append", help="install only this package; repeat for several")
    args = parser.parse_args()
    current = json.loads(read(STATE + "npm/current.json"))
    completion = json.loads(read(STATE + current["completion"]))
    registry = completion["dockerInputs"]["CEDAR_NPM_REGISTRY"]
    node = node_version()
    selected = [package for package in completion["packages"]
                if package.get("shrinkwrapSha256") and (not args.package or package["name"] in args.package)]
    print(f"Train {completion['version']}: {len(selected)} frontend package(s), Node {node}")
    results = [install(package, registry, node) for package in selected]
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
