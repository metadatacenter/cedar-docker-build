# check=skip=InvalidDefaultArgInFrom
# Declared in bin/cedar-images-base.sh and supplied by `cedarcli docker build`. No default: a build
# that was not given a version fails here rather than silently choosing one, which is exactly what
# the skipped lint check objects to.
ARG UBI9_VERSION
ARG UBI9_DIGEST
FROM registry.access.redhat.com/ubi9:${UBI9_VERSION}@${UBI9_DIGEST}

# Declared in bin/cedar-images-base.sh and supplied by `cedarcli docker build`. No default: a build
# that was not given a version fails rather than silently choosing one.
ARG KEYCLOAK_VERSION
ENV KEYCLOAK_VERSION=${KEYCLOAK_VERSION}
ARG KEYCLOAK_DIST=https://github.com/keycloak/keycloak/releases/download/$KEYCLOAK_VERSION/keycloak-$KEYCLOAK_VERSION.tar.gz
# Declared beside KEYCLOAK_VERSION in bin/cedar-images-base.sh, because the two must move together.
ARG KEYCLOAK_SHA256

RUN dnf install -y --setopt=install_weak_deps=False \
      tar gzip java-21-openjdk-headless glibc-langpack-en python3 python3-PyMySQL nc maven && \
    dnf clean all && \
    rm -rf /var/cache/dnf

# This used to be `ADD $KEYCLOAK_DIST`, which downloads but cannot verify. Keycloak publishes no
# checksum next to its release, so the digest is pinned in the manifest and checked here: the build
# fails rather than unpacking an archive that is not the one that was meant. GitHub's release
# downloads sometimes answer 503, as on 2026-12-10, so curl retries a transient answer before the
# build fails; a missing archive still fails at once.
RUN set -eux; \
    test -n "$KEYCLOAK_SHA256" || { echo "KEYCLOAK_SHA256 build argument is required"; exit 1; }; \
    mkdir -p /tmp/keycloak; \
    curl -fsSL --retry 5 --retry-delay 10 --retry-connrefused -o /tmp/keycloak/keycloak.tar.gz "$KEYCLOAK_DIST"; \
    echo "${KEYCLOAK_SHA256}  /tmp/keycloak/keycloak.tar.gz" | sha256sum -c -; \
    tar -xf /tmp/keycloak/keycloak.tar.gz -C /tmp/keycloak; \
    rm /tmp/keycloak/keycloak.tar.gz

RUN mv /tmp/keycloak/keycloak-* /opt/keycloak && mkdir -p /opt/keycloak/data
RUN chmod -R a+rwx /opt/keycloak

ENV LANG=en_US.UTF-8

RUN echo "keycloak:x:0:root" >> /etc/group && \
    echo "keycloak:x:1000:0:keycloak user:/opt/keycloak:/sbin/nologin" >> /etc/passwd

WORKDIR /opt/keycloak
# for demonstration purposes only, please make sure to use proper certificates in production instead
RUN keytool -genkeypair -storepass password -storetype PKCS12 -keyalg RSA -keysize 2048 -dname "CN=server" -alias server -ext "SAN:c=DNS:localhost,IP:127.0.0.1" -keystore conf/server.keystore


ARG CEDAR_MAVEN_VERSION
ENV CEDAR_VERSION=${CEDAR_MAVEN_VERSION}

RUN alternatives --display java | grep 'family java-21-openjdk' | awk '{print $4}' | xargs alternatives --set java

ADD config/m2/settings.xml /root/.m2/
ADD config/themes/cedar-03 /opt/keycloak/themes/cedar-03
ADD config/keycloak.conf /opt/keycloak/conf/.
RUN mkdir /opt/keycloak/data/import/
ADD config/keycloak-realm.CEDAR.development.2023-07-05.json /opt/keycloak/.

# Only the listener jar is copied, so only the jar is fetched, and from the repositories in settings.xml.
# Maven first fetches the dependency plugin itself from Central, which throttles a train's runners
# with HTTP 429. The wagon's retries come too quickly to outlast that, so the fetch backs off and
# tries again, as the server images' install_deps.sh does.
RUN n=0; \
    until mvn org.apache.maven.plugins:maven-dependency-plugin:3.5.0:get -Dtransitive=false -Dartifact=org.metadatacenter:cedar-keycloak-event-listener:${CEDAR_VERSION} -Dmaven.wagon.http.retryHandler.count=5; do \
      n=$((n + 1)); \
      if [ "$n" -ge 5 ]; then exit 1; fi; \
      echo "Fetching the listener jar failed; trying again in $((n * 20)) s"; \
      sleep $((n * 20)); \
    done && \
    mvn org.apache.maven.plugins:maven-dependency-plugin:3.5.0:copy -Dartifact=org.metadatacenter:cedar-keycloak-event-listener:${CEDAR_VERSION}:jar -DoutputDirectory=/opt/keycloak/providers -Dmdep.useBaseVersion=true && \
    rm -rf /root/.m2/repository

RUN /opt/keycloak/bin/kc.sh build --db=mysql --health-enabled=true --metrics-enabled=true

ADD scripts/initialize-realm.py /opt/keycloak/
ADD scripts/wait-and-init-mysql.py /opt/keycloak/
ADD scripts/docker-entrypoint.sh /opt/keycloak/

ENV KEYCLOAK_STATE_PATH=/opt/keycloak/data/state

RUN mkdir $KEYCLOAK_STATE_PATH && chown -R keycloak $KEYCLOAK_STATE_PATH

VOLUME $KEYCLOAK_STATE_PATH

USER 1000

EXPOSE 8080
EXPOSE 8443

ENTRYPOINT ["/opt/keycloak/docker-entrypoint.sh"]
