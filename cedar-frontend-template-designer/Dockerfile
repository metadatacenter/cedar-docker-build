# check=skip=InvalidDefaultArgInFrom
ARG NGINX_VERSION
ARG NGINX_DIGEST
FROM nginx:${NGINX_VERSION}@${NGINX_DIGEST}

ENV NPM_CONFIG_STRICT_ALLOW_SCRIPTS=true

COPY cedar-build-manifest.json /usr/local/share/cedar-build-manifest.json

ARG NODE_VERSION
ARG NODE_LINUX_AMD64_SHA256
ARG NODE_LINUX_ARM64_SHA256
ARG CEDAR_TEMPLATE_DESIGNER_NPM_VERSION

ARG CEDAR_NPM_REGISTRY
ENV CEDAR_NPM_NEXUS_REPO=${CEDAR_NPM_REGISTRY}
ENV CEDAR_HOME=/srv/cedar
ENV PACKAGE_NAME=cedar-template-designer
ENV PACKAGE_VERSION=${CEDAR_TEMPLATE_DESIGNER_NPM_VERSION}
ENV CEDAR_VERSION=3.0.17-SNAPSHOT

USER root

RUN set -eux; \
    test -n "$NODE_VERSION"; \
    test -n "$CEDAR_NPM_NEXUS_REPO"; \
    test -n "$CEDAR_TEMPLATE_DESIGNER_NPM_VERSION"; \
    apt-get update; \
    apt-get install -y --no-install-recommends ca-certificates curl libatomic1 xz-utils; \
    case "$(dpkg --print-architecture)" in \
      amd64) nodearch=x64; expected_sha="$NODE_LINUX_AMD64_SHA256" ;; \
      arm64) nodearch=arm64; expected_sha="$NODE_LINUX_ARM64_SHA256" ;; \
      *) echo "unsupported architecture: $(dpkg --print-architecture)"; exit 1 ;; \
    esac; \
    echo "$expected_sha" | grep -Eq '^[0-9a-f]{64}$'; \
    tarball="node-v${NODE_VERSION}-linux-${nodearch}.tar.xz"; \
    cd /tmp; \
    curl -fsSLO --retry 5 --retry-delay 10 --retry-connrefused "https://nodejs.org/dist/v${NODE_VERSION}/${tarball}"; \
    printf '%s  %s\n' "$expected_sha" "$tarball" | sha256sum -c -; \
    tar -xJf "$tarball" -C /usr/local --strip-components=1 --no-same-owner; \
    rm "$tarball"; \
    rm -rf /var/lib/apt/lists/*

WORKDIR /srv/cedar/cedar-template-designer

RUN set -eux; \
    tarball="${PACKAGE_NAME}-${PACKAGE_VERSION}.tgz"; \
    uri="${CEDAR_NPM_NEXUS_REPO}/${PACKAGE_NAME}/-/${tarball}"; \
    curl -fsSL "$uri" -o "/tmp/$tarball"; \
    actual_sha="$(sha256sum "/tmp/$tarball" | cut -d' ' -f1)"; \
    train="$(node -p "require('/usr/local/share/cedar-build-manifest.json').train || ''")"; \
    expected_sha="$(node -e 'const m=require("/usr/local/share/cedar-build-manifest.json"); const p=(m.packages||[]).filter(p=>p.name===process.env.PACKAGE_NAME&&p.version===process.env.PACKAGE_VERSION); if(p.length===1) process.stdout.write(p[0].tarballSha256||"")')"; \
    if [ -n "$train" ]; then \
      echo "$expected_sha" | grep -Eq '^[0-9a-f]{64}$'; \
      printf '%s  %s\n' "$expected_sha" "/tmp/$tarball" | sha256sum -c -; \
    else expected_sha="$actual_sha"; fi; \
    printf '%s\n' "$expected_sha" > /usr/local/share/cedar-package-sha256; \
    tar -xzf "/tmp/$tarball" --strip-components=1; \
    rm "/tmp/$tarball"; \
    test "$(node -p "require('./package.json').name")" = "$PACKAGE_NAME"; \
    test "$(node -p "require('./package.json').version")" = "$PACKAGE_VERSION"; \
    source_commit="$(node -p "require('./package.json').gitHead || ''")"; \
    [ -n "$source_commit" ] || source_commit="$(curl -fsSL "$CEDAR_NPM_NEXUS_REPO/$PACKAGE_NAME/$PACKAGE_VERSION" | node -e "let s=''; process.stdin.on('data', d => s += d).on('end', () => process.stdout.write(JSON.parse(s).gitHead || ''))")"; \
    echo "$source_commit" | grep -Eq '^[0-9a-f]{40}$'; \
    printf '%s\n' "$source_commit" > /usr/local/share/cedar-source-commit; \
    # A train package carries a shrinkwrap whose install scripts were each reviewed, so npm ci
    # refuses any script allowScripts does not name. A released package carries none, and a fresh
    # resolution can reach a newer patch its allowScripts never named; npm still runs only the
    # approved scripts and skips that one with a warning.
    npm config set @org.metadatacenter:registry "$CEDAR_NPM_NEXUS_REPO"; \
    if [ -n "$train" ]; then \
      test -f npm-shrinkwrap.json; \
      npm ci; \
    else npm install --strict-allow-scripts=false; fi

COPY scripts/docker-entrypoint.sh /docker-entrypoint.sh
COPY config/default.conf /etc/nginx/conf.d/default.conf
RUN chmod 0755 /docker-entrypoint.sh && mkdir -p /log

ENV CEDAR_APPLICATION_ID=cedar-template-designer

VOLUME ["/log"]
# nginx runs as the image's own unprivileged user: every vhost listens on a high port, the
# runtime writes (the start script or the index.html sed) stay inside the app home, and the pid file moves
# to /tmp because /var/run belongs to root.
RUN sed -i 's|^pid .*|pid /tmp/nginx.pid;|' /etc/nginx/nginx.conf && \
    mkdir -p /log && \
    chown -R nginx:nginx /var/cache/nginx "${CEDAR_HOME}" /log
USER nginx:nginx

EXPOSE 4202
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD curl -fsS http://127.0.0.1:4202/config/version.js >/dev/null || exit 1

ENTRYPOINT ["/docker-entrypoint.sh"]
CMD ["nginx", "-g", "daemon off;"]
