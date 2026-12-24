#!/bin/bash

set -Eeuo pipefail

export KC_BOOTSTRAP_ADMIN_USERNAME="${CEDAR_KEYCLOAK_ADMIN_USER}"
export KC_BOOTSTRAP_ADMIN_PASSWORD="${CEDAR_KEYCLOAK_ADMIN_PASSWORD}"

echo "Waiting for MySQL"

python3 -u /opt/keycloak/wait-and-init-mysql.py

echo "JAVA version ---"
# This image installs java-21-openjdk-headless with dnf and selects it through alternatives, so
# java is on PATH and JAVA_HOME is never set. Naming it unguarded was harmless until this script
# gained `set -u` in the same change, after which the diagnostic line aborted the entrypoint before
# Keycloak ever started, and the container restarted forever.
echo "JAVA_HOME=${JAVA_HOME:-unset; java is resolved from PATH by alternatives}"
java -version
echo "----------------"

# CVE-2026-114938 (Java4Shell): Keycloak decodes Base64 from requests that have not logged in, so
# it is the server this flaw reaches first. kc.sh adds JAVA_OPTS_APPEND to the JVM's own options.
export JAVA_OPTS_APPEND="-XX:-UseBASE64Intrinsics${JAVA_OPTS_APPEND:+ $JAVA_OPTS_APPEND}"

# A 22 import marker says nothing about compatibility with 26.
if [ ! -f "$KEYCLOAK_STATE_PATH/cedar-keycloak-26.done" ]; then
  python3 -u /opt/keycloak/initialize-realm.py
  touch "$KEYCLOAK_STATE_PATH/cedar-keycloak-26.done"
fi
unset KC_BOOTSTRAP_ADMIN_USERNAME KC_BOOTSTRAP_ADMIN_PASSWORD
exec /opt/keycloak/bin/kc.sh --verbose start --optimized
