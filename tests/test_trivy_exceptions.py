import datetime as dt
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bin"))

import report_base_digests  # noqa: E402
import trivy_exceptions  # noqa: E402


class TrivyExceptionsTest(unittest.TestCase):
    def test_checked_in_registry_is_valid_and_unexpired(self):
        images, _ = report_base_digests.load_manifest()
        active = trivy_exceptions.load_and_validate(known_images=set(images))
        self.assertIsInstance(active, list)

    def test_valid_exception_renders_scoped_trivyignore(self):
        data = {
            "schemaVersion": 1,
            "exceptions": [
                {
                    "id": "CVE-2026-12345",
                    "owner": "martin-oconnor",
                    "justification": "Upstream base package awaits distro backport; code path unreachable.",
                    "expires": "2027-06-01",
                    "images": ["cedar-infra-nginx"],
                },
                {
                    "id": "GHSA-1234-abcd-5678",
                    "owner": "platform-security",
                    "justification": "Dev-only transitive parser never executed at runtime.",
                    "expires": "2027-03-15",
                },
            ],
        }
        active = trivy_exceptions.validate_registry(data, today=dt.date(2026, 12, 29))
        nginx_ignore = trivy_exceptions.render_trivyignore(active, image="cedar-infra-nginx")
        self.assertIn("CVE-2026-12345", nginx_ignore)
        self.assertIn("GHSA-1234-abcd-5678", nginx_ignore)
        self.assertIn("owner=martin-oconnor", nginx_ignore)

        mongo_ignore = trivy_exceptions.render_trivyignore(active, image="cedar-infra-mongo")
        self.assertNotIn("CVE-2026-12345", mongo_ignore)
        self.assertIn("GHSA-1234-abcd-5678", mongo_ignore)

    def test_rejects_expired_exception(self):
        data = {
            "schemaVersion": 1,
            "exceptions": [
                {
                    "id": "CVE-2025-99999",
                    "owner": "martin-oconnor",
                    "justification": "Temporary waiver pending upstream patch release.",
                    "expires": "2026-12-28",
                }
            ],
        }
        with self.assertRaisesRegex(trivy_exceptions.TrivyExceptionError, "expired on 2026-12-28"):
            trivy_exceptions.validate_registry(data, today=dt.date(2026, 12, 29))

    def test_rejects_missing_or_placeholder_owner_justification_and_expiry(self):
        base = {
            "id": "CVE-2026-11111",
            "owner": "martin-oconnor",
            "justification": "Valid plain explanation for accepted temporary risk.",
            "expires": "2027-05-01",
        }
        for field, bad_value, expected in (
            ("owner", "", "'owner' is required"),
            ("owner", "TBD", "must name a real owner"),
            ("justification", "short", "at least 10 characters"),
            ("expires", "not-a-date", "ISO YYYY-MM-DD"),
            ("id", "NOT-A-CVE", "valid CVE"),
        ):
            with self.subTest(field=field, bad_value=bad_value):
                entry = dict(base, **{field: bad_value})
                with self.assertRaisesRegex(trivy_exceptions.TrivyExceptionError, expected):
                    trivy_exceptions.validate_registry(
                        {"schemaVersion": 1, "exceptions": [entry]},
                        today=dt.date(2026, 12, 29),
                    )

    def test_rejects_unknown_image_in_scope(self):
        data = {
            "schemaVersion": 1,
            "exceptions": [
                {
                    "id": "CVE-2026-22222",
                    "owner": "martin-oconnor",
                    "justification": "Valid plain explanation for accepted temporary risk.",
                    "expires": "2027-05-01",
                    "images": ["cedar-nonexistent"],
                }
            ],
        }
        with self.assertRaisesRegex(trivy_exceptions.TrivyExceptionError, "unknown image"):
            trivy_exceptions.validate_registry(
                data,
                today=dt.date(2026, 12, 29),
                known_images={"cedar-infra-nginx"},
            )


if __name__ == "__main__":
    unittest.main()
