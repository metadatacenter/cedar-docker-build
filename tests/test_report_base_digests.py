from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bin"))

import report_base_digests  # noqa: E402


class ReportBaseDigestsTest(unittest.TestCase):
    def test_parse_multistage_dockerfile_classifies_external_internal_stage_and_scratch(self):
        with tempfile.TemporaryDirectory() as tmp:
            dockerfile = Path(tmp) / "Dockerfile"
            dockerfile.write_text(
                "\n".join(
                    [
                        "ARG CEDAR_IMAGE_PREFIX=metadatacenter",
                        "ARG CEDAR_DOCKER_VERSION",
                        "ARG MAVEN_BUILDER_VERSION",
                        "ARG MAVEN_BUILDER_DIGEST",
                        "FROM ${CEDAR_IMAGE_PREFIX}/cedar-microservice:${CEDAR_DOCKER_VERSION} AS cedar-runtime",
                        "FROM scratch AS maven-seed",
                        "FROM maven:${MAVEN_BUILDER_VERSION}@${MAVEN_BUILDER_DIGEST} AS jarfetch",
                        "FROM cedar-runtime",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            refs = report_base_digests.parse_dockerfile_bases(
                "cedar-server-example",
                dockerfile,
                {
                    "CEDAR_IMAGE_PREFIX": "metadatacenter",
                    "CEDAR_DOCKER_VERSION": "3.0.16-SNAPSHOT",
                    "MAVEN_BUILDER_VERSION": "3.10.3-eclipse-temurin-21",
                    "MAVEN_BUILDER_DIGEST": "sha256:" + "a" * 64,
                },
            )
            self.assertEqual(["cedar", "scratch", "external", "stage"], [r.kind for r in refs])
            ext = refs[2]
            self.assertEqual("maven:3.10.3-eclipse-temurin-21", ext.tag_ref)
            self.assertEqual("sha256:" + "a" * 64, ext.pinned_digest)

    def test_build_report_detects_matched_drifted_unpinned_and_error_states(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "bin").mkdir()
            (root / "bin" / "cedar-images-base.sh").write_text(
                "\n".join(
                    [
                        "export IMAGE_VERSION=3.0.16-SNAPSHOT",
                        "export A_VERSION=1.0",
                        f"export A_DIGEST=sha256:{'1' * 64}",
                        "export B_VERSION=2.0",
                        f"export B_DIGEST=sha256:{'2' * 64}",
                        'CEDAR_DOCKER_IMAGES=("img-ok" "img-drift" "img-unpinned" "img-err")',
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            for name, content in (
                ("img-ok", "ARG A_VERSION\nARG A_DIGEST\nFROM alpine:${A_VERSION}@${A_DIGEST}\n"),
                ("img-drift", "ARG B_VERSION\nARG B_DIGEST\nFROM debian:${B_VERSION}@${B_DIGEST}\n"),
                ("img-unpinned", "FROM busybox:1.36\n"),
                ("img-err", f"FROM gone:9.9@sha256:{'9' * 64}\n"),
            ):
                (root / name).mkdir()
                (root / name / "Dockerfile").write_text(content, encoding="utf-8")

            def fake_inspector(tag_ref: str) -> dict:
                if tag_ref == "alpine:1.0":
                    return {
                        "ok": True,
                        "resolvedDigest": "sha256:" + "1" * 64,
                        "mediaType": "application/vnd.oci.image.index.v1+json",
                        "platforms": ["linux/amd64", "linux/arm64"],
                    }
                if tag_ref == "debian:2.0":
                    return {
                        "ok": True,
                        "resolvedDigest": "sha256:" + "f" * 64,
                        "mediaType": "application/vnd.oci.image.index.v1+json",
                        "platforms": ["linux/amd64"],
                    }
                if tag_ref == "busybox:1.36":
                    return {
                        "ok": True,
                        "resolvedDigest": "sha256:" + "3" * 64,
                        "mediaType": "application/vnd.oci.image.index.v1+json",
                        "platforms": ["linux/amd64", "linux/arm64"],
                    }
                return {"ok": False, "error": "manifest unknown"}

            report = report_base_digests.build_report(root, resolve=True, inspector=fake_inspector)
            self.assertEqual(4, report["imageCount"])
            self.assertEqual(
                {"matched": 1, "drifted": 1, "unpinned": 1, "error": 1, "unchecked": 0},
                report["summary"],
            )
            markdown = report_base_digests.render_markdown(report)
            self.assertIn("alpine:1.0", markdown)
            self.assertIn("drifted", markdown)
            self.assertIn("manifest unknown", markdown)
            self.assertIn("img-ok", markdown)

    def test_static_report_covers_all_31_repo_images_with_zero_unpinned(self):
        report = report_base_digests.build_report(ROOT, resolve=False)
        self.assertEqual(31, report["imageCount"])
        self.assertEqual(0, report["summary"]["unpinned"])
        self.assertEqual(0, report["summary"]["error"])
        self.assertGreaterEqual(report["externalBaseCount"], 13)


if __name__ == "__main__":
    unittest.main()
