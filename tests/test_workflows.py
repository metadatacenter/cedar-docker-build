from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bin"))

import report_base_digests  # noqa: E402


class WorkflowsContractTest(unittest.TestCase):
    def test_scheduled_image_builds_covers_all_31_images_and_digest_reporting(self):
        workflow = (ROOT / ".github" / "workflows" / "scheduled-image-builds.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("schedule:", workflow)
        self.assertIn("workflow_dispatch:", workflow)
        self.assertIn("issues: write", workflow)
        self.assertIn("bin/report_base_digests.py", workflow)
        self.assertIn("base-digests.json", workflow)
        self.assertIn("base-digests.md", workflow)
        self.assertIn("GITHUB_STEP_SUMMARY", workflow)
        self.assertIn("gh issue create", workflow)
        self.assertIn("gh issue comment", workflow)
        self.assertIn("gh issue close", workflow)

        images, _ = report_base_digests.load_manifest()
        # Standalone (10) + frontends (7) are enumerated in matrices; Java chain builds
        # cedar-java, cedar-microservice, plus cedar-server-* and cedar-admin-tool via CEDAR_DOCKER_IMAGES.
        for image in images:
            if image.startswith(("cedar-infra-", "cedar-frontend-")) or image in (
                "cedar-admin-kibana",
                "cedar-admin-phpmyadmin",
                "cedar-admin-redis-commander",
                "cedar-java",
                "cedar-microservice",
            ):
                with self.subTest(image=image):
                    self.assertIn(image, workflow)
        self.assertIn("cedar-server-*|cedar-admin-tool", workflow)

    def test_trivy_workflow_covers_all_31_images_sboms_and_exception_validation(self):
        workflow = (ROOT / ".github" / "workflows" / "trivy-scan.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("bin/trivy_exceptions.py validate", workflow)
        self.assertIn("bin/trivy_exceptions.py render", workflow)
        self.assertIn("security/trivy-exceptions.json", workflow)
        self.assertIn("cyclonedx", workflow)
        self.assertIn("os,library", workflow)

        images, _ = report_base_digests.load_manifest()
        for image in images:
            with self.subTest(image=image):
                self.assertIn(image, workflow)


if __name__ == "__main__":
    unittest.main()
