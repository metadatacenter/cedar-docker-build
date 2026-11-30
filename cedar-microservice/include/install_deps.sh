#!/bin/bash

# The MySQL driver used to be mysqlclient, a C extension, which meant adding MySQL's own package
# repository to install mysql-community-devel and compile against it. That repository was added over
# plain HTTP with its gpgkey also on plain HTTP and gpgcheck=0, so packages entered the base image of
# every CEDAR server unverified. PyMySQL is a pure-Python driver with the same DB-API surface, needs
# no repository and no compiler, and is what the Keycloak image already uses for the same job.
# It is installed with the other pip dependencies in the Dockerfile.

# The jar-fetch stage keeps Maven's repository in a BuildKit cache, so Maven's plugin and its
# dependencies are downloaded once rather than by every image. With about fifteen images building at
# once, Central throttled one of those downloads with HTTP 429. A train has no cache that outlives
# its runner, so it passes a repository restored from its own cache, mounted here as the seed.
# CEDAR's own artifacts never stay in the cache: a snapshot cached by an earlier build would stand
# in for the one this build must fetch.
# Named explicitly: Maven's default is under the user's home directory, which in the maven image is
# /root, not $HOME.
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

ARTIFACT=cedar-${CEDAR_SERVER_NAME}-server-application
ARTIFACT_FULL=org.metadatacenter:${ARTIFACT}:${CEDAR_VERSION}
MAVEN_SETTINGS=${CEDAR_HOME}/.m2/settings.xml

# A jar staged into the build context wins over the published one. Without this the image can
# only ever run code that has already reached Nexus, so a local change is invisible to Docker
# until it is published. Stage one with bin/stage-local-jar.sh.
LOCAL_JAR=${CEDAR_HOME}/local/cedar-server.jar

if [ -f "${LOCAL_JAR}" ]; then
  echo "Using the staged jar ${LOCAL_JAR}, skipping the Nexus download:"
  ls -l "${LOCAL_JAR}"
  cp "${LOCAL_JAR}" ./cedar-server.jar
else
  # Only the jar is copied, so only the jar is fetched. A transitive get resolved the artifact's whole
  # dependency tree, asking Nexus for each artifact first, and the old repoUrl named Nexus's root,
  # which is not a repository and could only miss.
  echo "Downloading microservice jar:"
  n=0
  until [ "$n" -ge 5 ]
  do
    mvn --settings "${MAVEN_SETTINGS}" -Dmaven.repo.local="${REPOSITORY}" org.apache.maven.plugins:maven-dependency-plugin:3.5.0:get -Dtransitive=false -Dartifact=${ARTIFACT_FULL} -Dmaven.wagon.http.retryHandler.count=5 && break
    echo "Downloading of jar failed. Retrying soon..."
    n=$((n+1))
    sleep $((n+15))
  done
  # Without these checks an image whose download failed every attempt was still built and
  # published, with no server jar, and its container restarted forever.
  if [ "$n" -ge 5 ]; then
    echo "Downloading ${ARTIFACT_FULL} failed after $n attempts" >&2
    exit 1
  fi
  mvn --settings "${MAVEN_SETTINGS}" -Dmaven.repo.local="${REPOSITORY}" org.apache.maven.plugins:maven-dependency-plugin:3.5.0:copy -Dartifact=${ARTIFACT_FULL}:jar -DoutputDirectory=. -Dmdep.useBaseVersion=true -Dmdep.stripVersion=true || exit 1
  echo "Renaming microservice jar:"
  mv ./${ARTIFACT}.jar ./cedar-server.jar || exit 1
fi
test -s ./cedar-server.jar || { echo "No server jar at $(pwd)/cedar-server.jar" >&2; exit 1; }
echo "Contents of current directory:"
ls -ls

echo "Extracting configuration file:"
jar xf cedar-server.jar config.yml
echo "Contents of current directory:"
ls -ls
