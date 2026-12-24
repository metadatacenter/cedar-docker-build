"""Initialize the Docker development realm through a loopback-only Keycloak Admin API."""
import json
import os
from pathlib import Path
import subprocess
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import build_opener, ProxyHandler, Request

HOME = Path("/opt/keycloak")
BASE = "http://127.0.0.1:8080"
REALM = "/admin/realms/CEDAR"
CLIENTS = ("cedar-angular-app", "cedar-frontend-bridging", "cedar-frontend-monitoring")
ISSUER = "exclude.issuer.from.auth.response"
MAPPERS = {
    "oidc-nonce-backwards-compatible-mapper": ("Nonce backwards compatible", {}),
    "oidc-session-state-mapper": ("Session State (session_state)", {
        key + ".token.claim": "true" for key in ("access", "id", "userinfo", "introspection")
    }),
}
http = build_opener(ProxyHandler({}))


def seed(host):
    source = HOME / "keycloak-realm.CEDAR.development.2023-07-05.json"
    return json.loads(source.read_text().replace(".metadatacenter.orgx", "." + host))


def admin_api():
    form = urlencode(dict(client_id="admin-cli", grant_type="password",
                          username=os.environ["KC_BOOTSTRAP_ADMIN_USERNAME"],
                          password=os.environ["KC_BOOTSTRAP_ADMIN_PASSWORD"]))
    with http.open(BASE + "/realms/master/protocol/openid-connect/token",
                   form.encode(), timeout=30) as response:
        token = json.load(response)["access_token"]

    def request(path, method="GET", body=None):
        headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
        data = json.dumps(body).encode() if body is not None else None
        req = Request(BASE + path, data=data, headers=headers, method=method)
        with http.open(req, timeout=60) as response:
            if method == "GET":
                return json.load(response)

    return request


def configure(api):
    try:
        api(REALM)
    except HTTPError as error:
        error.close()
        if error.code != 404:
            raise
        if (Path(os.environ["KEYCLOAK_STATE_PATH"]) / "cedar-keycloak-init.done").exists():
            raise RuntimeError("Previous import recorded but CEDAR missing. Check the database.") from error
        api("/admin/realms", "POST", seed(os.environ["CEDAR_HOST"]))

    # Keycloak 26 can return the email in username. Match by the exact server-side query,
    # as the admin tool does, without changing the realm's registration policy.
    for name in ("cedar-admin", "cadsr-admin"):
        users = api(REALM + "/users?exact=true&username=" + name)
        if len(users) != 1 or not users[0].get("id"):
            raise RuntimeError("Expected a unique bootstrap user " + name)

    for name in CLIENTS:
        clients = api(REALM + "/clients?clientId=" + name)
        if len(clients) != 1 or clients[0]["clientId"] != name:
            raise RuntimeError("Expected a unique browser client " + name)
        path = REALM + "/clients/" + clients[0]["id"]
        client = api(path)
        attrs = client.get("attributes", {})
        if attrs.get(ISSUER) != "true":
            api(path, "PUT", {"attributes": {**attrs, ISSUER: "true"}})
        models = path + "/protocol-mappers/models"
        existing = {mapper["protocolMapper"] for mapper in api(models)}
        for kind, (label, config) in MAPPERS.items():
            if kind not in existing:
                api(models, "POST", {"name": label, "protocol": "openid-connect",
                                     "protocolMapper": kind, "config": config})


def main():
    # Keep the Compose readiness port closed until migration and client updates both succeed.
    process = subprocess.Popen([str(HOME / "bin/kc.sh"), "start", "--optimized",
                                "--http-host=127.0.0.1", "--http-port=8080",
                                "--http-management-port=9001", "--cache=local"])
    try:
        deadline = time.monotonic() + 300
        while process.poll() is None and time.monotonic() < deadline:
            try:
                with http.open("http://127.0.0.1:9001/health/ready", timeout=5):
                    break
            except HTTPError as error:
                error.close()
            except (URLError, TimeoutError):
                pass
            time.sleep(1)
        else:
            raise RuntimeError("Keycloak did not become ready during initialization")
        configure(admin_api())
    finally:
        process.terminate()
        process.wait(timeout=30)


if __name__ == "__main__":
    main()
