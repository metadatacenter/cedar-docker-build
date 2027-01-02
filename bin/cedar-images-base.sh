#!/bin/bash

# Base script containing configuration information for CEDAR Docker images.
# Lists all directories containing CEDAR Docker image specifications.
# Image names share one configurable repository prefix. Existing installations retain the Docker
# Hub namespace unless they export a registry host and optional namespace before sourcing this file.

export CEDAR_IMAGE_PREFIX="${CEDAR_IMAGE_PREFIX:-metadatacenter}"
# A registry-backed train can keep the two non-runtime Java bases in a separate repository. Local
# and legacy builds retain one prefix because this defaults to the runtime prefix.
export CEDAR_BASE_IMAGE_PREFIX="${CEDAR_BASE_IMAGE_PREFIX:-${CEDAR_IMAGE_PREFIX}}"

export IMAGE_VERSION=3.0.17-SNAPSHOT
export CEDAR_MAVEN_VERSION=3.0.17-SNAPSHOT
# A completed immutable train overrides the compatibility development tag. cedarcli sets this for
# ordinary published-artifact builds; --local deliberately leaves the snapshot tag in place.
if [ -n "${CEDAR_TRAIN_VERSION:-}" ]; then
  export IMAGE_VERSION="${CEDAR_TRAIN_VERSION}"
  export CEDAR_MAVEN_VERSION="${CEDAR_TRAIN_VERSION}"
fi

# npm registries do not allow a version to be overwritten like a Maven SNAPSHOT. The frontend
# images therefore consume exact immutable package versions: a release where one has been
# published, otherwise a commit-specific prerelease produced by
# `cedar-development/ops/build/publish-frontend-package.sh`. Never replace these with the moving `dev`
# dist-tag. These inputs identify the exact source payload assembled into each image.
export CEDAR_TEMPLATE_EDITOR_NPM_VERSION=3.0.11
export CEDAR_WORKSPACE_NPM_VERSION=3.0.11
export CEDAR_TEMPLATE_DESIGNER_NPM_VERSION=3.0.11
export CEDAR_OPENVIEW_NPM_VERSION=3.0.11
export CEDAR_OPENVIEW_CEE_NPM_VERSION=2.0.51
export CEDAR_CONTENT_NPM_VERSION=3.0.11
export CEDAR_MONITORING_NPM_VERSION=3.0.11
export CEDAR_BRIDGING_NPM_VERSION=3.0.11
# The registry those packages, and the shared components they depend on, are installed from.
# Nexus removes a prerelease from npm-cedar three days after upload and a release thirty days
# after it. Compatibility builds use retained releases; trains supply their own registry and pins.
export CEDAR_NPM_REGISTRY=https://nexus.bmir.stanford.edu/repository/npm-cedar-releases

# The locked persistence and infrastructure server versions, declared once and inherited by the
# images that install them: no Dockerfile spells a version out, each takes it as a build argument
# with no default, and `cedarcli docker build` supplies it from here. This is the same rule
# cedar-parent applies to the Java estate, where a child names the dependency and never the version.
#
# These are build inputs, not environment configuration. They belong beside the Dockerfiles they
# feed and are identical in every environment, which is why they are not in set-env-*.sh or a
# compose .env with the hosts and passwords: nothing here is allowed to differ between development,
# staging and production.
#
# The `# renovate:` lines are what let Renovate maintain this file; keep them attached.
# Every external base image also pins its multi-architecture manifest-list/index digest right beside
# its semantic version so both linux/amd64 and linux/arm64 resolve reproducibly while version checks
# continue to read clean semantic `*_VERSION` values.
# renovate: datasource=docker depName=mongo
export MONGO_VERSION=8.0.40
# The 8.4 LTS line, deliberately rather than the 9.x innovation line the native install drifted onto:
# an innovation release is superseded roughly quarterly, which is the opposite of a locked version.
# renovate: datasource=docker depName=mysql
export MYSQL_VERSION=8.4.13
export MYSQL_DIGEST=sha256:40cbe63f35f4ebcf8261d4bf3eceabce8a7d0043fef38b36315206a0c91a60ea
# renovate: datasource=docker depName=neo4j
export NEO4J_VERSION=5.26.35
# renovate: datasource=docker depName=neo4j tag=5.26.35-community
export NEO4J_DIGEST=sha256:1d8d184679210c332c1ce719bc6b4d17dbed03ee80c419d0c10296fe6ecf3fd5
# renovate: datasource=docker depName=redis
export REDIS_VERSION=7.2.17
export REDIS_DIGEST=sha256:6a8e28edea75d4d5e9c98447447cc6c69f5ddb451f79177b10d76e877a6bdee5
# renovate: datasource=docker depName=opensearchproject/opensearch
export OPENSEARCH_VERSION=2.19.9
export OPENSEARCH_DIGEST=sha256:a18d1ba5245830372a50c159074e35caefbd9bf8300a3183815a5b6bae181b43
# Dashboards tracks OPENSEARCH_VERSION so server and client stay aligned; its multi-arch index
# digest is pinned separately because it is a distinct image repository.
# renovate: datasource=docker depName=opensearchproject/opensearch-dashboards tag=2.19.9
export OPENSEARCH_DASHBOARDS_DIGEST=sha256:3af0368d7d8738056d2538a0deaf681fbeec063600c9fb353abc9b0d7239825f
# renovate: datasource=github-releases depName=keycloak/keycloak
export KEYCLOAK_VERSION=26.8.4
# Keycloak publishes no checksum alongside its GitHub release, so the digest is pinned here instead
# and verified at build time. It is version-specific: change one of these two and you must change
# the other, which is why they sit together. sha256sum of keycloak-${KEYCLOAK_VERSION}.tar.gz.
export KEYCLOAK_SHA256=2668ac3b86df262d3ee1356ab90610606d2648ef7f0cce7b718d62be52e9f9cd

# nginx is declared here for the same reason but not locked for the same one. The six above are
# locked because moving one is a data migration; nginx holds no data, so it is pinned only so a
# rebuild produces the same bytes, and it may move whenever someone wants it to. Eight images are
# built on it — the reverse proxy and all seven frontends — and each used to restate the number.
# renovate: datasource=docker depName=nginx
export NGINX_VERSION=1.31.11
export NGINX_DIGEST=sha256:b7045cf4e8f06ed868be035be6769cf74868104a44c0f137edb65385c9ebbae1

# The OS bases, pinned to both version tags and multi-architecture manifest digests so a re-pushed
# tag cannot silently change image bytes.
# renovate: datasource=docker depName=registry.access.redhat.com/ubi9
export UBI9_VERSION=9.8
export UBI9_DIGEST=sha256:87f66688da4e206d5a1877088626c542288a5ccd97898cf363b588d57817e6be
# renovate: datasource=docker depName=node
export NODE_VERSION=26.15.1
# renovate: datasource=docker depName=node tag=26.15.1-bookworm
export NODE_BOOKWORM_DIGEST=sha256:46b1474ea201f33d5e7e48161021d9951de265d886ec0e638ebfb430ac3e84be
# Pinned sha256 checksums for official Node.js Linux tarballs downloaded into frontend nginx images.
export NODE_LINUX_AMD64_SHA256=382e7f8a496c242fcfa2063d23d7904cb5b0629a6cb059e26548f047511e41ae
export NODE_LINUX_ARM64_SHA256=47740c479c839dec174bfffccda8207540211c4d33031759fa168472f2fa6420
# renovate: datasource=docker depName=ubuntu
export UBUNTU_VERSION=20.04
export UBUNTU_DIGEST=sha256:8feb4d8ca5354def3d8fce243717141ce31e2c428701f6682bd2fafe15388214

# The Node the AngularJS frontend images build with, distinct from NODE_VERSION above because they
# are genuinely two different Nodes. Moved off end-of-life Node 16 on 2026-08-27, verified by
# building cedar-frontend-main on this version and watching its start-time gulp build complete and
# nginx serve the result.
# renovate: datasource=node-version depName=node
export NODE_FRONTEND_VERSION=22.23.2
# renovate: datasource=docker depName=node tag=22.23.2-bookworm
export NODE_FRONTEND_BOOKWORM_DIGEST=sha256:dd5847a04b0deee391fa145f1f4c6d214196668b6bcc7988ebed67249f226844
export NODE_FRONTEND_LINUX_AMD64_SHA256=d60acfe00a2932254bb0ad20e01b0d74397a0875595de719654b214f4b03f307
export NODE_FRONTEND_LINUX_ARM64_SHA256=fff4078c5def658577f92c88db7db3bc0072924bfb93fe52c1e744a54e94abb8

# Maven exists only in the throwaway jar-fetch stage of each server image. Pin its maintained
# builder image here so those 15 builds do not install an unversioned Maven RPM through UBI.
# renovate: datasource=docker depName=maven
export MAVEN_BUILDER_VERSION=3.10.3-eclipse-temurin-21
export MAVEN_BUILDER_DIGEST=sha256:f730a52ec8fe6a7d1de467e7e06f5dc002691ef6c631ef6b7fb166f56b6e1ba2

# The build arguments those versions become, derived from the declarations above so that adding a
# server stays a one-line change. `cedarcli docker build` reads the same declarations directly and
# is the only builder; this exists for the CI jobs, which build images individually.
# Passing every argument to every image is deliberate: Docker ignores one a Dockerfile does not
# declare, and the alternative is a second place recording which image installs which server.
cedar_server_build_args() {
  local name
  printf ' --build-arg CEDAR_IMAGE_PREFIX=%s' "${CEDAR_BASE_IMAGE_PREFIX}"
  printf ' --build-arg CEDAR_DOCKER_VERSION=%s' "${IMAGE_VERSION}"
  for name in $(grep -oE '^export [A-Z0-9_]+(_VERSION|_DIGEST|_SHA256|_REGISTRY)=' "${BASH_SOURCE[0]}" | sed 's/^export //; s/=$//'); do
    [ "${name}" = "IMAGE_VERSION" ] && continue
    printf ' --build-arg %s=%s' "${name}" "${!name}"
  done
}

CEDAR_DOCKER_IMAGES=(
  "cedar-admin-kibana"
  "cedar-admin-phpmyadmin"
  "cedar-admin-redis-commander"
  "cedar-admin-tool"

  "cedar-frontend-content"
  "cedar-frontend-main"
  "cedar-frontend-monitoring"
  "cedar-frontend-bridging"
  "cedar-frontend-openview"
  "cedar-frontend-workspace"
  "cedar-frontend-template-designer"

  "cedar-infra-keycloak"
  "cedar-infra-mongo"
  "cedar-infra-mysql"
  "cedar-infra-neo4j"
  "cedar-infra-nginx"
  "cedar-infra-opensearch"
  "cedar-infra-redis-persistent"

  "cedar-java"
  "cedar-microservice"

  "cedar-server-artifact"
  "cedar-server-bridge"
  "cedar-server-group"
  "cedar-server-messaging"
  "cedar-server-monitor"
  "cedar-server-openview"
  "cedar-server-repo"
  "cedar-server-resource"
  "cedar-server-terminology"
  "cedar-server-user"
  "cedar-server-worker"
)

cedar_image_prefix_for() {
  case "$1" in
    cedar-java|cedar-microservice) printf '%s' "${CEDAR_BASE_IMAGE_PREFIX}" ;;
    *) printf '%s' "${CEDAR_IMAGE_PREFIX}" ;;
  esac
}
