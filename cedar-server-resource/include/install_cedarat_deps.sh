#!/bin/bash
set -euo pipefail

# Match the local server jar when cedarcli stages the bootstrap tool alongside it.
if [ -f "${CEDAR_HOME}/local/cedar-admin-tool.jar" ]; then
  cp "${CEDAR_HOME}/local/cedar-admin-tool.jar" ./cedar-admin-tool.jar
  jar tf cedar-admin-tool.jar > /dev/null
  exit 0
fi

# Seeds and prunes the cached Maven repository as the microservice's install_deps.sh does, which
# says why.
REPOSITORY=${CEDAR_HOME}/.m2/repository
SEED=${CEDAR_HOME}/maven-seed/repository
if [ -d "${REPOSITORY}" ]; then
  if [ -d "${SEED}" ]; then
    cp -Rn "${SEED}/." "${REPOSITORY}/"
  fi
  rm -rf "${REPOSITORY}/org/metadatacenter"
  trap 'rm -rf "${REPOSITORY}/org/metadatacenter"' EXIT
fi

echo "Current working directory:"
pwd

ARTIFACT=cedar-admin-tool
MAVEN_SETTINGS=${CEDAR_HOME}/.m2/settings.xml

# Only the jar is copied, so only the jar is fetched. A transitive get resolved the artifact's whole
# dependency tree, asking Nexus for each artifact first, and the old repoUrl named Nexus's root,
# which is not a repository and could only miss.
echo "Downloading admin tool jar:"
n=0
until [ "$n" -ge 5 ]
do
  mvn --settings "${MAVEN_SETTINGS}" -Dmaven.repo.local="${REPOSITORY}" org.apache.maven.plugins:maven-dependency-plugin:3.5.0:get -Dtransitive=false -Dartifact=org.metadatacenter:${ARTIFACT}:${CEDAR_VERSION} -Dmaven.wagon.http.retryHandler.count=5 && break
  echo "Downloading of jar failed. Retrying soon..."
  n=$((n+1))
  sleep $((n+15))
done
mvn --settings "${MAVEN_SETTINGS}" -Dmaven.repo.local="${REPOSITORY}" org.apache.maven.plugins:maven-dependency-plugin:3.5.0:copy -Dartifact=org.metadatacenter:${ARTIFACT}:${CEDAR_VERSION}:jar -DoutputDirectory=. -Dmdep.useBaseVersion=true -Dmdep.stripVersion=true
echo "Contents of current directory:"
ls -ls

# A failed download must fail the image build, never a fresh deployment weeks later.
test -s "${ARTIFACT}.jar"
jar tf "${ARTIFACT}.jar" > /dev/null
