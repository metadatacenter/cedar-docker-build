import json
from pathlib import Path
import re
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bin"))

import report_base_digests  # noqa: E402


DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
BLANKET_UPGRADE_RE = re.compile(
    r"\b(?:microdnf|dnf|yum)\s+(?:-[A-Za-z]+\s+)*(?:update|upgrade)\b"
    r"|\bapt-get\s+(?:-[A-Za-z]+\s+)*(?:upgrade|dist-upgrade|full-upgrade)\b"
    r"|\bapk\s+(?:-[A-Za-z]+\s+)*upgrade\b"
)


class ImageReproducibilityTest(unittest.TestCase):
    def test_all_31_dockerfiles_match_manifest_inventory(self):
        images, _ = report_base_digests.load_manifest()
        dockerfiles = sorted(path.parent.name for path in ROOT.glob("*/Dockerfile"))
        self.assertEqual(31, len(images))
        self.assertEqual(sorted(images), dockerfiles)

    def test_every_external_from_pins_a_valid_sha256_digest(self):
        images, manifest_vars = report_base_digests.load_manifest()
        external_count = 0
        for image in images:
            dockerfile = ROOT / image / "Dockerfile"
            text = dockerfile.read_text(encoding="utf-8")
            declared_args = set(re.findall(r"^\s*ARG\s+([A-Za-z_][A-Za-z0-9_]*)", text, re.MULTILINE))
            refs = report_base_digests.parse_dockerfile_bases(image, dockerfile, manifest_vars)
            for ref in refs:
                if ref.kind != "external":
                    continue
                external_count += 1
                with self.subTest(image=image, line=ref.line_number, raw=ref.raw_ref):
                    self.assertIn(
                        "@",
                        ref.raw_ref,
                        f"{image}/Dockerfile:{ref.line_number} must pin a @sha256: digest",
                    )
                    _, raw_digest = ref.raw_ref.split("@", 1)
                    var_match = re.fullmatch(r"\$\{([A-Z0-9_]+_DIGEST)\}", raw_digest)
                    if var_match:
                        var_name = var_match.group(1)
                        self.assertIn(
                            var_name,
                            declared_args,
                            f"{image}/Dockerfile must declare ARG {var_name}",
                        )
                        self.assertIn(
                            var_name,
                            manifest_vars,
                            f"{var_name} must be exported in bin/cedar-images-base.sh",
                        )
                    self.assertIsNotNone(ref.pinned_digest)
                    self.assertRegex(
                        ref.pinned_digest,
                        DIGEST_RE,
                        f"{image}/Dockerfile:{ref.line_number} resolved digest {ref.pinned_digest!r} is invalid",
                    )
        self.assertGreaterEqual(external_count, 25)

    def test_no_dockerfile_runs_blanket_os_package_upgrades(self):
        for dockerfile in sorted(ROOT.glob("*/Dockerfile")):
            with self.subTest(image=dockerfile.parent.name):
                for line_number, line in enumerate(
                    dockerfile.read_text(encoding="utf-8").splitlines(), start=1
                ):
                    if line.lstrip().startswith("#"):
                        continue
                    self.assertNotRegex(
                        line,
                        BLANKET_UPGRADE_RE,
                        f"{dockerfile.parent.name}/Dockerfile:{line_number} must not run blanket OS upgrades",
                    )

    def test_package_installs_clean_caches_and_avoid_extra_recommends(self):
        for dockerfile in sorted(ROOT.glob("*/Dockerfile")):
            text = dockerfile.read_text(encoding="utf-8")
            with self.subTest(image=dockerfile.parent.name):
                if "apt-get install" in text:
                    self.assertIn("rm -rf /var/lib/apt/lists/*", text)
                    self.assertNotIn("apt-utils", text)
                if "microdnf" in text and "install" in text:
                    self.assertIn("microdnf clean all", text)
                if "dnf install" in text or "dnf -y install" in text:
                    self.assertIn("dnf clean all", text)

    def test_downloaded_external_distributions_verify_checksums_or_signatures(self):
        # Keycloak tarball verifies pinned KEYCLOAK_SHA256
        keycloak = (ROOT / "cedar-infra-keycloak" / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("KEYCLOAK_SHA256", keycloak)
        self.assertIn("sha256sum -c -", keycloak)

        # MongoDB gosu verifies both pinned SHA-256 and GPG signature
        mongo = (ROOT / "cedar-infra-mongo" / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("sha256sum -c -", mongo)
        self.assertIn("gpg --batch --verify /usr/local/bin/gosu.asc /usr/local/bin/gosu", mongo)

        # Node.js tarballs in frontends verify pinned manifest SHA-256 checksums
        for image, prefix in (
            ("cedar-frontend-main", "NODE_FRONTEND_LINUX_"),
            ("cedar-frontend-workspace", "NODE_LINUX_"),
            ("cedar-frontend-template-designer", "NODE_LINUX_"),
        ):
            with self.subTest(image=image):
                text = (ROOT / image / "Dockerfile").read_text(encoding="utf-8")
                self.assertIn(f"ARG {prefix}AMD64_SHA256", text)
                self.assertIn(f"ARG {prefix}ARM64_SHA256", text)
                self.assertIn("sha256sum -c -", text)
                self.assertNotIn("SHASUMS256.txt", text)

    def test_cedar_server_build_args_exports_all_digest_and_checksum_pins(self):
        result = subprocess.run(
            ["bash", "-c", "source bin/cedar-images-base.sh && cedar_server_build_args"],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=True,
        )
        args_output = result.stdout
        _, manifest_vars = report_base_digests.load_manifest()
        for name, value in manifest_vars.items():
            if name.endswith(("_DIGEST", "_SHA256")):
                with self.subTest(var=name):
                    self.assertIn(f"--build-arg {name}={value}", args_output)

    def test_renovate_custom_managers_cover_all_manifest_pins_without_lookaheads(self):
        config = json.loads((ROOT / "renovate.json").read_text(encoding="utf-8"))
        manifest_text = (ROOT / "bin" / "cedar-images-base.sh").read_text(encoding="utf-8")
        managers = config.get("customManagers", [])
        self.assertGreaterEqual(len(managers), 3)

        matched_lines = 0
        for manager in managers:
            for pattern in manager.get("matchStrings", []):
                # Renovate uses RE2 for custom regex managers; negative/positive lookaheads fail RE2.
                self.assertNotIn("(?!", pattern)
                self.assertNotIn("(?=", pattern)
                python_pattern = pattern.replace("(?<", "(?P<")
                matches = list(re.finditer(python_pattern, manifest_text))
                self.assertTrue(matches, f"Renovate pattern matched nothing: {pattern}")
                matched_lines += len(matches)

        comment_count = len(re.findall(r"^# renovate:", manifest_text, re.MULTILINE))
        self.assertEqual(
            comment_count,
            matched_lines,
            "Every `# renovate:` annotation in bin/cedar-images-base.sh must match exactly one custom manager",
        )


if __name__ == "__main__":
    unittest.main()
