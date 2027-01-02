# check=skip=InvalidDefaultArgInFrom
# Declared in bin/cedar-images-base.sh and supplied by `cedarcli docker build`. No default: a build
# that was not given a version fails here rather than silently choosing one, which is exactly what
# the skipped lint check objects to.
ARG UBUNTU_VERSION
ARG UBUNTU_DIGEST
FROM ubuntu:${UBUNTU_VERSION}@${UBUNTU_DIGEST}

# add our user and group first to make sure their IDs get assigned consistently, regardless of whatever dependencies get added
RUN set -eux; \
	groupadd --gid 999 --system mongodb; \
	useradd --uid 999 --system --gid mongodb --home-dir /data/db mongodb; \
	mkdir -p /data/db /data/configdb; \
	chown -R mongodb:mongodb /data/db /data/configdb

RUN set -eux; \
	apt-get update; \
	apt-get install -y --no-install-recommends \
		ca-certificates \
		dirmngr \
		gnupg \
		jq \
		numactl \
		procps \
	; \
	rm -rf /var/lib/apt/lists/*

# grab gosu for easy step-down from root (https://github.com/tianon/gosu/releases)
ENV GOSU_VERSION 1.20
# js-yaml used to be downloaded here from a raw GitHub URL with no verification, directly below a
# gosu download that is GPG-verified. It was also unreachable: the entrypoint loads it only to parse
# a --config file, and run.sh starts mongod with flags. Removed rather than verified.

RUN set -ex; \
	\
	savedAptMark="$(apt-mark showmanual)"; \
	apt-get update; \
	apt-get install -y --no-install-recommends \
		wget \
	; \
	rm -rf /var/lib/apt/lists/*; \
	\
	dpkgArch="$(dpkg --print-architecture | awk -F- '{ print $NF }')"; \
	case "$dpkgArch" in \
		amd64) gosuSha256="b1892636c281590f34bc63c1118f058cd9de66c4ea463772e3909672d8b302ac" ;; \
		arm64) gosuSha256="c216cb762520edb5ab0acb21cb9bc4bcc5f1544d365e8952a21514f04ea233ee" ;; \
		*) echo "unsupported architecture for gosu: $dpkgArch"; exit 1 ;; \
	esac; \
	wget -O /usr/local/bin/gosu "https://github.com/tianon/gosu/releases/download/$GOSU_VERSION/gosu-$dpkgArch"; \
	wget -O /usr/local/bin/gosu.asc "https://github.com/tianon/gosu/releases/download/$GOSU_VERSION/gosu-$dpkgArch.asc"; \
	printf '%s  /usr/local/bin/gosu\n' "$gosuSha256" | sha256sum -c -; \
	export GNUPGHOME="$(mktemp -d)"; \
	gpg --batch --keyserver hkps://keys.openpgp.org --recv-keys B42F6819007F00F88E364FD4036A9C25BF357DD4; \
	gpg --batch --verify /usr/local/bin/gosu.asc /usr/local/bin/gosu; \
	gpgconf --kill all; \
	rm -rf "$GNUPGHOME" /usr/local/bin/gosu.asc; \
	\
	apt-mark auto '.*' > /dev/null; \
	apt-mark manual $savedAptMark > /dev/null; \
	apt-get purge -y --auto-remove -o APT::AutoRemove::RecommendsImportant=false; \
	\
# smoke test
	chmod +x /usr/local/bin/gosu; \
	gosu --version; \
	gosu nobody true

RUN mkdir /docker-entrypoint-initdb.d

RUN set -ex; \
	export GNUPGHOME="$(mktemp -d)"; \
	set -- '4B0752C1BCA238C0B4EE14DC41DE058A4E7DCA05'; \
	for key; do \
		gpg --batch --keyserver keyserver.ubuntu.com --recv-keys "$key"; \
	done; \
	mkdir -p /etc/apt/keyrings; \
	gpg --batch --export "$@" > /etc/apt/keyrings/mongodb.gpg; \
	gpgconf --kill all; \
	rm -rf "$GNUPGHOME"

# Allow build-time overrides (eg. to build image with MongoDB Enterprise version)
# Options for MONGO_PACKAGE: mongodb-org OR mongodb-enterprise
# Options for MONGO_REPO: repo.mongodb.org OR repo.mongodb.com
# Example: docker build --build-arg MONGO_PACKAGE=mongodb-enterprise --build-arg MONGO_REPO=repo.mongodb.com .
ARG MONGO_PACKAGE=mongodb-org
ARG MONGO_REPO=repo.mongodb.org
ENV MONGO_PACKAGE=${MONGO_PACKAGE} MONGO_REPO=${MONGO_REPO}

# Declared in bin/cedar-images-base.sh and supplied by `cedarcli docker build`. No default: a build
# that was not given a version fails rather than silently choosing one. The series the apt
# repository is keyed on is derived from it, so there is still only one version to change.
ARG MONGO_VERSION
ENV MONGO_VERSION=${MONGO_VERSION}

RUN test -n "$MONGO_VERSION" || { echo "MONGO_VERSION build argument is required"; exit 1; } \
	&& MONGO_MAJOR="${MONGO_VERSION%.*}" \
	&& echo "deb [ signed-by=/etc/apt/keyrings/mongodb.gpg ] https://$MONGO_REPO/apt/ubuntu focal/${MONGO_PACKAGE%-unstable}/$MONGO_MAJOR multiverse" | tee "/etc/apt/sources.list.d/${MONGO_PACKAGE%-unstable}.list"

RUN set -x \
# installing "mongodb-enterprise" pulls in "tzdata" which prompts for input
	&& export DEBIAN_FRONTEND=noninteractive \
	&& apt-get update \
	&& apt-get install -y \
		${MONGO_PACKAGE}=$MONGO_VERSION \
		${MONGO_PACKAGE}-server=$MONGO_VERSION \
		${MONGO_PACKAGE}-shell=$MONGO_VERSION \
		${MONGO_PACKAGE}-mongos=$MONGO_VERSION \
		${MONGO_PACKAGE}-tools=$MONGO_VERSION \
	&& rm -rf /var/lib/apt/lists/* \
	&& rm -rf /var/lib/mongodb \
	&& mv /etc/mongod.conf /etc/mongod.conf.orig

VOLUME /data/db /data/configdb

# ensure that if running as custom user that "mongosh" has a valid "HOME"
# https://github.com/docker-library/mongo/issues/524
ENV HOME /data/db

ENV MONGO_SCRIPTS_DIR /opt/mongo/scripts
ENV MONGO_CONFIG_DIR /opt/mongo/config

# add resources
ADD scripts $MONGO_SCRIPTS_DIR
ADD config $MONGO_CONFIG_DIR

# mongod config
ENV MONGO_STORAGE_ENGINE wiredTiger
ENV MONGO_AUTH true
ENV MONGO_JOURNALING true
ENV MONGO_DB_PATH /data/db
ENV MONGO_LOG_PATH /data/log
ENV MONGO_STATE_PATH /data/state

#CEDAR config
ENV CEDAR_MONGO_APP_DATABASE_NAME cedar

VOLUME $MONGO_DB_PATH
VOLUME $MONGO_LOG_PATH
VOLUME $MONGO_STATE_PATH

RUN ls /usr/local/bin/

EXPOSE 27017

WORKDIR $MONGO_SCRIPTS_DIR

ENTRYPOINT ["./docker-entrypoint.sh"]

CMD ["./run.sh"]
