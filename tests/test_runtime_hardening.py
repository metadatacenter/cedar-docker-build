import json
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]


class RuntimeHardeningTest(unittest.TestCase):
    def test_default_image_and_maven_versions_are_aligned(self):
        manifest = (ROOT / "bin" / "cedar-images-base.sh").read_text(encoding="utf-8")
        image = re.search(r"^export IMAGE_VERSION=(\S+)$", manifest, re.MULTILINE)
        maven = re.search(r"^export CEDAR_MAVEN_VERSION=(\S+)$", manifest, re.MULTILINE)
        self.assertIsNotNone(image)
        self.assertIsNotNone(maven)
        self.assertEqual(image.group(1), maven.group(1))

    def test_every_cedar_base_image_reference_uses_the_configurable_identity(self):
        cedar_base = re.compile(r"^FROM\s+\S*cedar-(?:java|microservice):\S+")
        configurable = re.compile(
            r"^FROM \$\{CEDAR_IMAGE_PREFIX\}/cedar-(?:java|microservice):"
            r"\$\{CEDAR_DOCKER_VERSION\}(?: AS [A-Za-z0-9._-]+)?$"
        )
        references = []
        for dockerfile in sorted(ROOT.glob("*/Dockerfile")):
            for line_number, line in enumerate(
                dockerfile.read_text(encoding="utf-8").splitlines(), start=1
            ):
                if cedar_base.match(line):
                    references.append((dockerfile, line_number, line))
                    self.assertRegex(
                        line,
                        configurable,
                        f"{dockerfile.relative_to(ROOT)}:{line_number} must use the configurable "
                        "CEDAR image prefix and version",
                    )
        self.assertTrue(references, "No internal CEDAR base-image references were found")

    def test_seeded_template_creator_can_manage_value_constraints(self):
        seed = (ROOT / "cedar-infra-neo4j/config/neo4j-create-cedar-admin.cypher").read_text()
        self.assertIn('"templateCreator"', seed)
        for action in ("create", "read", "update", "delete"):
            self.assertEqual(1, seed.count(f'"permission_value-constraint_{action}"'))

    def test_keycloak_realm_seed_contains_no_generated_key_material(self):
        realm = json.loads((
            ROOT
            / "cedar-infra-keycloak"
            / "config"
            / "keycloak-realm.CEDAR.development.2023-07-05.json"
        ).read_text(encoding="utf-8"))
        providers = realm.get("components", {}).get(
            "org.keycloak.keys.KeyProvider", []
        )
        self.assertEqual(
            [],
            providers,
            "Realm seeds must let each Keycloak installation generate unique providers",
        )

    def test_keycloak_realm_seed_keeps_password_grants_off_the_browser_clients(self):
        realm = json.loads((
            ROOT
            / "cedar-infra-keycloak"
            / "config"
            / "keycloak-realm.CEDAR.development.2023-07-05.json"
        ).read_text(encoding="utf-8"))
        clients = {client["clientId"]: client for client in realm["clients"]}
        web = clients["cedar-angular-app"]
        self.assertFalse(web["directAccessGrantsEnabled"])
        self.assertEqual("S256", web["attributes"]["pkce.code.challenge.method"])
        for name in ("cedar-frontend-bridging", "cedar-frontend-monitoring"):
            self.assertFalse(clients[name]["directAccessGrantsEnabled"], name)
        tests = clients["cedar-e2e"]
        self.assertTrue(tests["directAccessGrantsEnabled"])
        self.assertFalse(tests["standardFlowEnabled"])
        self.assertEqual("true", tests["attributes"]["cedar.provision-users"])
        self.assertLessEqual(realm["accessTokenLifespan"], 300)
        self.assertLessEqual(realm["accessCodeLifespan"], 60)

    def test_mongo_apt_source_uses_signed_https_only(self):
        dockerfile = (ROOT / "cedar-infra-mongo" / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn(
            "deb [ signed-by=/etc/apt/keyrings/mongodb.gpg ] https://$MONGO_REPO/apt/ubuntu "
            "focal/${MONGO_PACKAGE%-unstable}/$MONGO_MAJOR multiverse",
            dockerfile,
        )
        self.assertNotRegex(dockerfile, r"http://\S+/apt/ubuntu")

    def test_microservice_base_runs_as_fixed_non_root_user_without_dead_toolchain(self):
        dockerfile = (ROOT / "cedar-microservice" / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("USER cedar:cedar", dockerfile)
        self.assertIn("useradd --uid 10001 --gid 10001", dockerfile)
        for package in ("gcc", "python3-devel", "yum-utils"):
            self.assertNotRegex(dockerfile, rf"microdnf[^\n]*install[^\n]*\b{package}\b")

    def test_java_runtime_images_fetch_their_jars_in_a_throwaway_stage(self):
        java = (ROOT / "cedar-java" / "Dockerfile").read_text(encoding="utf-8")
        for package in ("maven", "wget", "bsdtar", "unzip"):
            self.assertNotRegex(
                java,
                rf"microdnf[^\n]*install[^\n]*\b{package}\b",
                "cedar-java is a runtime base; build tooling belongs in the jar-fetch stage",
            )
        for dockerfile in sorted(ROOT.glob("cedar-server-*/Dockerfile")):
            with self.subTest(dockerfile=dockerfile.parent.name):
                text = dockerfile.read_text(encoding="utf-8")
                self.assertIn("AS jarfetch", text)
                self.assertIn("FROM maven:${MAVEN_BUILDER_VERSION}@${MAVEN_BUILDER_DIGEST} AS jarfetch", text)
                self.assertNotRegex(text, r"microdnf[^\n]*install[^\n]*\bmaven\b")
                self.assertIn(
                    "COPY --from=jarfetch --chown=cedar:cedar",
                    text,
                    "the runtime stage takes the fetched jars and nothing else from the fetch stage",
                )
                fetch = text.split(" AS jarfetch", 1)[1].split("\nFROM cedar-runtime", 1)[0]
                runtime = text.rsplit("\nFROM cedar-runtime", 1)[1]
                self.assertIn("install_deps.sh", fetch)
                self.assertNotIn(
                    "install_deps.sh", runtime,
                    "the runtime stage must not run Maven",
                )

        installer = (ROOT / "cedar-microservice" / "include" / "install_deps.sh").read_text(
            encoding="utf-8"
        )
        self.assertEqual(
            2,
            installer.count('mvn --settings "${MAVEN_SETTINGS}"'),
            "the Maven builder runs as root, so both fetch commands must explicitly select the "
            "CEDAR repository settings copied from the runtime image",
        )

    def test_server_log_volumes_match_the_dropwizard_log_directories(self):
        expected = "ENV LOGDIR=${CEDAR_HOME}/log/cedar-${CEDAR_SERVER_NAME}-server/"
        for dockerfile in sorted(ROOT.glob("cedar-server-*/Dockerfile")):
            with self.subTest(dockerfile=dockerfile.parent.name):
                self.assertIn(expected, dockerfile.read_text(encoding="utf-8"))

    def test_frontend_nginx_runs_unprivileged(self):
        for dockerfile in sorted(ROOT.glob("cedar-frontend-*/Dockerfile")):
            with self.subTest(dockerfile=dockerfile.parent.name):
                text = dockerfile.read_text(encoding="utf-8")
                self.assertIn(
                    "ENV CEDAR_HOME=/srv/cedar",
                    text,
                    "the app-home variable used during ownership setup must be defined",
                )
                self.assertIn("USER nginx:nginx", text)
                self.assertIn("pid /tmp/nginx.pid;", text)
                self.assertRegex(
                    text, r"chown -R nginx:nginx [^\n]*/var/cache/nginx",
                    "nginx's cache and the app home must belong to the unprivileged user",
                )

    def test_infra_nginx_runs_unprivileged(self):
        dockerfile = (ROOT / "cedar-infra-nginx" / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("USER nginx:nginx", dockerfile)
        self.assertIn("pid /tmp/nginx.pid;", dockerfile)
        self.assertIn("rm -f /etc/nginx/conf.d/default.conf", dockerfile)
        self.assertIn("EXPOSE 8080 8443", dockerfile)
        self.assertNotIn("EXPOSE 80 443", dockerfile)
        self.assertRegex(
            dockerfile,
            r"chown -R nginx:nginx [^\n]*/var/cache/nginx",
            "nginx's cache, config, and log directories must belong to the unprivileged user",
        )
        global_conf = (
            ROOT / "cedar-infra-nginx" / "config" / "config-cedar-global.inc.conf"
        ).read_text(encoding="utf-8")
        self.assertRegex(global_conf, r"port_in_redirect\s+off;")
        self.assertIn("map $server_port $cedar_forwarded_port", global_conf)
        self.assertRegex(
            global_conf,
            r"proxy_set_header\s+X-Forwarded-Port\s+\$cedar_forwarded_port;",
        )
        vhosts = [
            path
            for path in sorted((ROOT / "cedar-infra-nginx" / "config").glob("*.inc.conf"))
            if path.name not in ("config-cedar-global.inc.conf", "module-geo.inc.conf")
        ]
        self.assertEqual(21, len(vhosts))
        for vhost in vhosts:
            with self.subTest(vhost=vhost.name):
                text = vhost.read_text(encoding="utf-8")
                self.assertRegex(text, r"listen\s+8080;")
                self.assertRegex(text, r"listen\s+8443 ssl;")
                self.assertNotRegex(text, r"listen\s+80;")
                self.assertNotRegex(text, r"listen\s+443 ssl;")

    def test_no_server_downgrades_the_shared_redis_client(self):
        for dockerfile in sorted(ROOT.glob("cedar-server-*/Dockerfile")):
            with self.subTest(dockerfile=dockerfile.parent.name):
                self.assertNotIn("redis==2.10.6", dockerfile.read_text(encoding="utf-8"))

    def test_runtime_uses_a_user_owned_ca_truststore(self):
        dockerfile = (ROOT / "cedar-microservice" / "Dockerfile").read_text(encoding="utf-8")
        entrypoint = (
            ROOT / "cedar-microservice" / "scripts" / "docker-entrypoint.sh"
        ).read_text(encoding="utf-8")
        self.assertIn("CEDAR_TRUSTSTORE", dockerfile)
        self.assertIn('-keystore "${CEDAR_TRUSTSTORE}"', entrypoint)
        self.assertIn('-Djavax.net.ssl.trustStore="${CEDAR_TRUSTSTORE}"', entrypoint)
        self.assertNotIn("${JAVA_HOME}/lib/security/cacerts", entrypoint)

    def test_server_and_keycloak_jvms_start_with_the_base64_intrinsic_off(self):
        """CVE-2026-114938: both entrypoints pass the flag to the JVM they exec."""
        microservice = (
            ROOT / "cedar-microservice" / "scripts" / "docker-entrypoint.sh"
        ).read_text()
        keycloak = (
            ROOT / "cedar-infra-keycloak" / "scripts" / "docker-entrypoint.sh"
        ).read_text()

        self.assertIn("exec java -XX:-UseBASE64Intrinsics ${CEDAR_JAVA_OPTS}", microservice)
        self.assertIn("-XX:MaxRAMPercentage=65.0", microservice)
        self.assertIn('export JAVA_OPTS_APPEND="-XX:-UseBASE64Intrinsics', keycloak)
        self.assertLess(
            keycloak.index("export JAVA_OPTS_APPEND="),
            keycloak.index("exec /opt/keycloak/bin/kc.sh --verbose start"))

    def test_immediate_security_base_updates_are_applied(self):
        java = (ROOT / "cedar-java" / "Dockerfile").read_text(encoding="utf-8")
        manifest = (ROOT / "bin" / "cedar-images-base.sh").read_text(encoding="utf-8")
        self.assertNotIn("17.0.8_7-jre-ubi9-minimal", java)
        nginx = re.search(r"^export NGINX_VERSION=(\S+)$", manifest, re.MULTILINE)
        self.assertIsNotNone(nginx)
        self.assertNotEqual("1.23.4", nginx.group(1))

    def test_renovate_configuration_exposes_a_dashboard_and_manages_base_pins(self):
        config = json.loads((ROOT / "renovate.json").read_text(encoding="utf-8"))
        self.assertTrue(config["dependencyDashboard"])
        managers = config["customManagers"]
        self.assertTrue(any("bin/cedar-images-base" in " ".join(
            manager.get("managerFilePatterns", [])) for manager in managers))
        java = (ROOT / "cedar-java" / "Dockerfile").read_text(encoding="utf-8")
        self.assertRegex(java, r"^FROM eclipse-temurin:", re.MULTILINE)
        manifest = (ROOT / "bin" / "cedar-images-base.sh").read_text(encoding="utf-8")
        self.assertRegex(manifest, r"(?m)^export MAVEN_BUILDER_VERSION=\S+$")


    def test_frontend_nginx_configs_match_esbuild_hashed_bundles_and_return_404_when_missing(self):
        configs = sorted(ROOT.glob("cedar-frontend-*/config/default.conf"))
        self.assertEqual(7, len(configs))
        for cfg in configs:
            with self.subTest(frontend=cfg.parents[1].name):
                text = cfg.read_text(encoding="utf-8")
                self.assertIn('location ~ "(?:\\.[0-9a-f]{16}|-[A-Z2-7]{8})\\.(js|css)$"', text)
                self.assertIn('add_header Cache-Control "public, max-age=31536000, immutable";', text)
                self.assertNotIn('immutable" always;', text)
                self.assertIn("try_files $uri =404;", text)


    def test_frontend_workspace_marks_workspace_build_entry_no_store(self):
        cfg = (ROOT / "cedar-frontend-workspace" / "config" / "default.conf").read_text(encoding="utf-8")
        self.assertIn("location = /workspace-build/index.html", cfg)
        self.assertIn('add_header Cache-Control "no-store" always;', cfg)

    def test_frontend_main_entrypoint_writes_build_info(self):
        script = (ROOT / "cedar-frontend-main" / "scripts" / "docker-entrypoint.sh").read_text(encoding="utf-8")
        self.assertIn("app/config/build-info.json", script)
        self.assertIn("/usr/local/share/cedar-package-sha256", script)


if __name__ == "__main__":
    unittest.main()
