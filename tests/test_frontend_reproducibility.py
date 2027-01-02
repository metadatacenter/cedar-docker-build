import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FRONTENDS = (
    "cedar-frontend-main",
    "cedar-frontend-workspace",
    "cedar-frontend-template-designer",
    "cedar-frontend-openview",
    "cedar-frontend-content",
    "cedar-frontend-monitoring",
    "cedar-frontend-bridging",
)
SOURCE_FRONTENDS = (
    "cedar-frontend-main",
    "cedar-frontend-workspace",
    "cedar-frontend-template-designer",
)


class FrontendReproducibilityTest(unittest.TestCase):

    def dockerfile(self, image: str) -> str:
        return (ROOT / image / "Dockerfile").read_text(encoding="utf-8")

    def test_every_frontend_enforces_the_manifest_tarball_hash_for_trains(self):
        for image in FRONTENDS:
            with self.subTest(image=image):
                dockerfile = self.dockerfile(image)
                self.assertIn("tarballSha256", dockerfile)
                self.assertIn("sha256sum -c -", dockerfile)
                self.assertIn("cedar-build-manifest.json", dockerfile)

    def test_source_frontends_use_the_vendored_shrinkwrap(self):
        for image in SOURCE_FRONTENDS:
            with self.subTest(image=image):
                dockerfile = self.dockerfile(image)
                self.assertIn("test -f npm-shrinkwrap.json", dockerfile)
                self.assertIn("npm ci", dockerfile)
                self.assertNotIn("npm install -g", dockerfile)

    def test_openview_extracts_the_verified_cee_tarball_without_train_npm_install(self):
        dockerfile = self.dockerfile("cedar-frontend-openview")
        self.assertIn('install_package "@org.metadatacenter/cedar-embeddable-editor"', dockerfile)
        # OpenView no longer loads web-component polyfills, so the image installs none.
        self.assertNotIn("webcomponents", dockerfile)
        self.assertIn("package_field", dockerfile)
        self.assertNotIn("--registry=https://registry.npmjs.org", dockerfile)

    def test_every_image_whose_app_loads_cee_from_node_modules_carries_it(self):
        # npm leaves node_modules out of a published tarball, so the application package alone
        # cannot serve the editor its page asks for.
        stages = []
        for application in ("openview", "bridging"):
            with self.subTest(application=application):
                dockerfile = self.dockerfile(f"cedar-frontend-{application}")
                self.assertIn(
                    f"COPY --from={application}-runtime-assets "
                    "/runtime-assets/node_modules/cedar-embeddable-editor \\\n"
                    f"  /srv/cedar/cedar-{application}-dist/node_modules/cedar-embeddable-editor\n",
                    dockerfile,
                )
                self.assertIn("test -s node_modules/cedar-embeddable-editor/", dockerfile)
                stage = dockerfile[dockerfile.index("FROM node:"):dockerfile.index("FROM nginx:")]
                stages.append(stage.replace(f"{application}-runtime-assets", "runtime-assets"))
        self.assertEqual(stages[0], stages[1])

    def test_openview_local_build_selects_the_cee_release_channel_from_the_version(self):
        dockerfile = self.dockerfile("cedar-frontend-openview")
        self.assertIn("grep -q -- '-dev\\.'", dockerfile)
        self.assertIn(
            "cedar-embeddable-editor@npm:@org.metadatacenter/cedar-embeddable-editor@",
            dockerfile,
        )
        self.assertIn(
            'cee_package="cedar-embeddable-editor@${CEDAR_OPENVIEW_CEE_NPM_VERSION}"',
            dockerfile,
        )

    def test_main_uses_the_lockfile_local_gulp_binary(self):
        entrypoint = (
            ROOT / "cedar-frontend-main" / "scripts" / "docker-entrypoint.sh"
        ).read_text(encoding="utf-8")
        self.assertIn("./node_modules/.bin/gulp", entrypoint)
        self.assertNotIn("\ngulp\n", entrypoint)


if __name__ == "__main__":
    unittest.main()
