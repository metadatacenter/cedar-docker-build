import importlib.util
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError


ROOT = Path(__file__).resolve().parents[1] / "cedar-infra-keycloak"
spec = importlib.util.spec_from_file_location("initialize", ROOT / "scripts/initialize-realm.py")
kc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kc)


class KeycloakInitializationTest(unittest.TestCase):
    def test_import_once_and_resume_without_replacing_the_realm(self):
        created = []
        models = {}
        attributes = {}
        writes = []

        def api(path, method="GET", body=None):
            if method != "GET":
                writes.append(path)
            if path == kc.REALM:
                if not created:
                    raise HTTPError(path, 404, "missing", {}, None)
                return created[0]
            if path == "/admin/realms":
                self.assertEqual("POST", method)
                created.append(body)
                return
            if path.startswith(kc.REALM + "/users?exact=true&username="):
                # Keycloak 26 returns the email even when the stored username matched.
                return [{"username": "user@example.test", "id": "unique"}]
            if "?clientId=" in path:
                name = path.split("=")[-1]
                return [{"clientId": name, "id": name}]
            if path.endswith("/protocol-mappers/models"):
                items = models.setdefault(path, [])
                if method == "POST":
                    items.append(body)
                return items
            if method == "PUT":
                attributes[path] = body["attributes"]
            return {"attributes": attributes.get(path, {"custom": "keep"})}

        with TemporaryDirectory() as state, patch.dict(os.environ, KEYCLOAK_STATE_PATH=state,
                                                        CEDAR_HOST="example.test"), \
                patch.object(kc, "HOME", ROOT / "config"):
            kc.configure(api)
            writes.clear()
            kc.configure(api)
        self.assertEqual([], writes)
        self.assertEqual(1, len(created))
        self.assertTrue(created[0]["registrationEmailAsUsername"])
        self.assertEqual(3, len(attributes))
        self.assertEqual(3, len(models))
        for values in attributes.values():
            self.assertEqual({"custom": "keep", kc.ISSUER: "true"}, values)
        for items in models.values():
            self.assertCountEqual([item["protocolMapper"] for item in items],
                                  ["oidc-nonce-backwards-compatible-mapper", "oidc-session-state-mapper"])

    def test_missing_realm_with_old_state_or_denied_read_must_not_seed(self):
        with TemporaryDirectory() as state, patch.dict(os.environ, KEYCLOAK_STATE_PATH=state):
            Path(state, "cedar-keycloak-init.done").touch()
            for status, exc in [(404, RuntimeError), (403, HTTPError)]:
                api = Mock(side_effect=HTTPError(kc.REALM, status, "failed", {}, None))
                with self.assertRaises(exc):
                    kc.configure(api)
                api.assert_called_once_with(kc.REALM)

    def test_missing_or_ambiguous_bootstrap_identity_stops_initialization(self):
        for users in ([], [{"id": "one"}, {"id": "two"}]):
            api = Mock(side_effect=[{}, users])
            with self.assertRaisesRegex(RuntimeError, "cedar-admin"):
                kc.configure(api)
