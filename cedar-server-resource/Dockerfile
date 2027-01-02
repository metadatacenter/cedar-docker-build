# check=skip=InvalidDefaultArgInFrom
ARG CEDAR_IMAGE_PREFIX=metadatacenter
ARG CEDAR_DOCKER_VERSION
ARG MAVEN_BUILDER_VERSION
ARG MAVEN_BUILDER_DIGEST

# The jar is fetched from Nexus with Maven in a stage the runtime image never keeps, so the
# served image carries neither Maven nor the JDK its RPM drags in.
FROM ${CEDAR_IMAGE_PREFIX}/cedar-microservice:${CEDAR_DOCKER_VERSION} AS cedar-runtime
# A Maven repository to start from. Empty here; a train passes one with
# --build-context maven-seed=<dir>, restored from its own cache, so Maven fetches its plugin once a
# train rather than once an image.
FROM scratch AS maven-seed
FROM maven:${MAVEN_BUILDER_VERSION}@${MAVEN_BUILDER_DIGEST} AS jarfetch
ARG CEDAR_MAVEN_VERSION
ENV CEDAR_HOME=/cedar
ENV HOME=${CEDAR_HOME}
ENV CEDAR_VERSION=${CEDAR_MAVEN_VERSION}
ENV CEDAR_SERVER_NAME=resource
WORKDIR ${CEDAR_HOME}/app
COPY --from=cedar-runtime ${CEDAR_HOME}/.m2/ ${CEDAR_HOME}/.m2/
COPY --from=cedar-runtime ${CEDAR_HOME}/install_deps.sh ${CEDAR_HOME}/install_deps.sh
# Empty unless bin/stage-local-jar.sh has staged a locally built jar here.
COPY local/ ${CEDAR_HOME}/local/
ADD include/install_cedarat_deps.sh ${CEDAR_HOME}/
RUN --mount=type=cache,id=cedar-jarfetch-maven,target=/cedar/.m2/repository,sharing=locked \
    --mount=type=bind,from=maven-seed,target=/cedar/maven-seed \
    ${CEDAR_HOME}/install_cedarat_deps.sh
RUN --mount=type=cache,id=cedar-jarfetch-maven,target=/cedar/.m2/repository,sharing=locked \
    --mount=type=bind,from=maven-seed,target=/cedar/maven-seed \
    ${CEDAR_HOME}/install_deps.sh

FROM cedar-runtime

ENV CEDAR_SERVER_NAME=resource

ENV CEDAR_RESOURCE_HTTP_PORT=9007
ENV CEDAR_RESOURCE_ADMIN_PORT=9107

ENV CEDAR_ARTIFACT_HTTP_PORT=9001

ADD scripts/pre-docker-entrypoint.sh ${CEDAR_HOME}/

ENV LOGDIR=${CEDAR_HOME}/log/cedar-${CEDAR_SERVER_NAME}-server/
RUN mkdir -p ${LOGDIR}
VOLUME ${LOGDIR}

ADD scripts/cedarat.sh ${CEDAR_HOME}/app

EXPOSE ${CEDAR_RESOURCE_HTTP_PORT} ${CEDAR_RESOURCE_ADMIN_PORT}

COPY --from=jarfetch --chown=cedar:cedar ${CEDAR_HOME}/app/ ${CEDAR_HOME}/app/
