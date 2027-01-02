# check=skip=InvalidDefaultArgInFrom
# Declared in bin/cedar-images-base.sh and supplied by `cedarcli docker build`. No default: a build
# that was not given a version fails here rather than silently choosing one, which is exactly what
# the skipped lint check objects to.
ARG NEO4J_VERSION
ARG NEO4J_DIGEST
FROM neo4j:${NEO4J_VERSION}-community@${NEO4J_DIGEST}

# Debian fixed CVE-2026-146371 in this package after the newest base image for this Neo4j version was
# built. Only this package is upgraded. Remove the step once the pinned base carries 6.12.123-1 or
# later, so that the build no longer depends on Debian's package servers. Nothing else here needs
# apt: the Compose healthcheck probes the browser port with wget, which the base image carries.
RUN apt-get update && \
    apt-get install -y --no-install-recommends --only-upgrade linux-libc-dev && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /var/lib/neo4j

RUN mkdir /state

VOLUME /logs
VOLUME /state

ADD scripts/docker-entrypoint-wrapper.sh /docker-entrypoint-wrapper.sh
ADD scripts/neo4j-init.sh /neo4j-init.sh
ADD config/neo4j-create-cedar-admin.cypher /neo4j-create-cedar-admin.cypher

# The jar carries the Neo4j version in its name, so match it rather than spelling it out: a version
# bump would otherwise fail here, and silently ship without APOC if the failure were tolerated.
RUN mv /var/lib/neo4j/labs/apoc-*-core.jar /var/lib/neo4j/plugins/.

RUN echo 'dbms.security.procedures.unrestricted=algo.*,apoc.*' >> conf/neo4j.conf

# A transaction waits at most this long for a lock, where Neo4j's default is no limit. A wait that
# outlasts it fails as a transient error, so a request ends instead of holding its thread.
RUN echo 'db.lock.acquisition.timeout=30s' >> conf/neo4j.conf

ENTRYPOINT ["/docker-entrypoint-wrapper.sh"]
CMD ["neo4j"]
