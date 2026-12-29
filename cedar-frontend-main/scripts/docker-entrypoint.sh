#!/bin/bash
set -e

echo "Executing sed"

echo "Exporting CEDAR_FRONTEND_local_REST_HOST"
export CEDAR_FRONTEND_local_REST_HOST="${CEDAR_HOST}"

echo "Exporting CEDAR_FRONTEND_local_UI_HOST"
export CEDAR_FRONTEND_local_UI_HOST="${CEDAR_HOST}"

# Defaults used by the native server build too. Never dump the full container environment to logs.
export CEDAR_GA4_TRACKING_ID="${CEDAR_GA4_TRACKING_ID:-false}"
export CEDAR_DATACITE_ENABLED="${CEDAR_DATACITE_ENABLED:-false}"
export CEDAR_FRONTEND_BEHAVIOR="${CEDAR_FRONTEND_BEHAVIOR:-server}"
export CEDAR_FRONTEND_TARGET="${CEDAR_FRONTEND_TARGET:-local}"
export CEDAR_VERSION_MODIFIER="${CEDAR_VERSION_MODIFIER:-}"

export CEDAR_SOURCE_COMMIT="$(cat /usr/local/share/cedar-source-commit)"
if [[ ! "$CEDAR_SOURCE_COMMIT" =~ ^[0-9a-f]{40}$ ]]; then
  echo "image carries an invalid source commit" >&2
  exit 1
fi

echo "Executing gulp"

./node_modules/.bin/gulp

echo "Gulp terminated, content served by Nginx"

package_sha256=$(cat /usr/local/share/cedar-package-sha256)
if [[ ! "$package_sha256" =~ ^[0-9a-f]{64}$ ]]; then
  echo "image carries an invalid npm package digest" >&2
  exit 1
fi

bundle_sha256=$(
  find app -type f ! -path 'app/config/build-info.json' -print0 \
    | LC_ALL=C sort -z \
    | xargs -0 sha256sum \
    | sha256sum \
    | cut -d' ' -f1
)

CEDAR_SOURCE_COMMIT="$CEDAR_SOURCE_COMMIT" \
CEDAR_PACKAGE_SHA256="$package_sha256" \
CEDAR_BUNDLE_SHA256="$bundle_sha256" \
node <<'NODE'
const fs = require('fs');

const info = {
  application: process.env.PACKAGE_NAME || 'cedar-template-editor',
  version: process.env.CEDAR_VERSION,
  versionModifier: process.env.CEDAR_VERSION_MODIFIER,
  packageVersion: process.env.PACKAGE_VERSION,
  packageSha256: process.env.CEDAR_PACKAGE_SHA256,
  sourceCommit: process.env.CEDAR_SOURCE_COMMIT,
  sourceDirty: false,
  bundleSha256: process.env.CEDAR_BUNDLE_SHA256,
};
fs.writeFileSync('app/config/build-info.json', `${JSON.stringify(info, null, 2)}\n`);
NODE

exec "$@"
