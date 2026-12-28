#!/bin/bash
PRE_SCRIPT="${CEDAR_HOME}/pre-docker-entrypoint.sh"
echo "Looking for Pre Entrypoint script" $PRE_SCRIPT
WAIT_SCRIPT="${CEDAR_HOME}/wait-for-dependencies.sh"

# Every server waits for the backends it was given. Stop rather than start a server whose
# dependencies were not satisfied: this only fires on misconfiguration, because every wait script
# blocks until its backend answers rather than giving up, so a slow backend still just delays
# startup as before.
echo "Waiting for dependencies"
if ! $WAIT_SCRIPT; then
  echo "Dependency wait failed; refusing to start the server"
  exit 1
fi

if [ ! -r "${CEDAR_HOME}/ca/ca.crt" ]; then
  echo "CEDAR CA certificate is missing or unreadable: ${CEDAR_HOME}/ca/ca.crt"
  exit 1
fi
"${JAVA_HOME}/bin/keytool" -delete -alias cedar \
  -keystore "${CEDAR_TRUSTSTORE}" -storepass changeit >/dev/null 2>&1 || true
if ! "${JAVA_HOME}/bin/keytool" -importcert -noprompt -trustcacerts \
  -file "${CEDAR_HOME}/ca/ca.crt" -alias cedar \
  -keystore "${CEDAR_TRUSTSTORE}" -storepass changeit; then
  echo "Could not import the CEDAR CA certificate into ${CEDAR_TRUSTSTORE}"
  exit 1
fi

# Optional per-server hook, for work that is not a dependency wait. Only the resource server has
# one: it does the first-run database bootstrap.
if [ -f $PRE_SCRIPT ]; then
  echo "Executing Pre-Entrypoint script"
  if ! $PRE_SCRIPT; then
    echo "Pre-Entrypoint script failed; refusing to start the server"
    exit 1
  fi
else
  echo "Pre-Entrypoint script not found"
fi

echo --------------------------------------------------------------------------------
echo Starting CEDAR ${CEDAR_SERVER_NAME} server
echo - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - 

# CEDAR_JAVA_OPTS is deliberately unquoted: it carries whitespace-separated JVM flags, and the
# native controller passes exactly the same ones with -D. The local terminology store is configured
# this way — the server reads terminologyStore.* system properties rather than the environment — so
# without this hook a containerized server cannot be given it at all.
#
# CVE-2026-114938 (Java4Shell): on x86-64 CPUs with AVX-512 VBMI, HotSpot's Base64 decode intrinsic
# writes past its buffer when handed a crafted string. The flag turns the intrinsic off for every
# server; it comes first so CEDAR_JAVA_OPTS can override it. Drop it only once cedar-java is built
# on a JDK that has the fix.
# Bound JVM heap to the container memory limit instead of 25% of host VM RAM.
# Placed before caller-provided CEDAR_JAVA_OPTS so an explicit -Xmx override wins.
CEDAR_JAVA_OPTS="-XX:InitialRAMPercentage=20.0 -XX:MaxRAMPercentage=65.0${CEDAR_JAVA_OPTS:+ ${CEDAR_JAVA_OPTS}}"
exec java -XX:-UseBASE64Intrinsics ${CEDAR_JAVA_OPTS} \
  -Djavax.net.ssl.trustStore="${CEDAR_TRUSTSTORE}" \
  -Djavax.net.ssl.trustStorePassword=changeit \
  -jar /cedar/app/cedar-server.jar \
  server \
  "/cedar/app/config.yml"
echo --------------------------------------------------------------------------------
echo
