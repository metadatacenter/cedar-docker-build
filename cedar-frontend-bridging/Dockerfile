# check=skip=InvalidDefaultArgInFrom
# Declared in bin/cedar-images-base.sh and supplied by `cedarcli docker build`. No default: a build
# that was not given a version fails here rather than silently choosing one, which is exactly what
# the skipped lint check objects to.
ARG NODE_FRONTEND_VERSION
ARG NODE_FRONTEND_BOOKWORM_DIGEST
ARG NGINX_VERSION
ARG NGINX_DIGEST

# The editor version is the one cedar-frontend-openview takes: a build pins one CEE for both images.
FROM node:${NODE_FRONTEND_VERSION}-bookworm@${NODE_FRONTEND_BOOKWORM_DIGEST} AS bridging-runtime-assets

ARG CEDAR_OPENVIEW_CEE_NPM_VERSION

WORKDIR /runtime-assets
COPY cedar-build-manifest.json /runtime-assets/cedar-build-manifest.json
RUN set -eux; \
    test -n "$CEDAR_OPENVIEW_CEE_NPM_VERSION"; \
    train="$(node -p "require('/runtime-assets/cedar-build-manifest.json').train || ''")"; \
    if [ -n "$train" ]; then \
      apt-get update; \
      apt-get install -y --no-install-recommends ca-certificates curl; \
      package_field() { \
        node -e 'const [name,version,field]=process.argv.slice(1); const m=require("/runtime-assets/cedar-build-manifest.json"); const p=(m.packages||[]).filter(p=>p.name===name&&p.version===version); if(p.length!==1||!p[0][field]) process.exit(2); process.stdout.write(p[0][field])' "$1" "$2" "$3"; \
      }; \
      install_package() { \
        package_name="$1"; package_version="$2"; destination="$3"; archive="/tmp/package.tgz"; \
        uri="$(package_field "$package_name" "$package_version" tarball)"; \
        expected_sha="$(package_field "$package_name" "$package_version" tarballSha256)"; \
        echo "$expected_sha" | grep -Eq '^[0-9a-f]{64}$'; \
        curl -fsSL "$uri" -o "$archive"; \
        printf '%s  %s\n' "$expected_sha" "$archive" | sha256sum -c -; \
        mkdir -p "$destination"; \
        tar -xzf "$archive" -C "$destination" --strip-components=1; \
        rm "$archive"; \
      }; \
      install_package "@org.metadatacenter/cedar-embeddable-editor" "$CEDAR_OPENVIEW_CEE_NPM_VERSION" node_modules/cedar-embeddable-editor; \
      rm -rf /var/lib/apt/lists/*; \
    else \
      if echo "$CEDAR_OPENVIEW_CEE_NPM_VERSION" | grep -q -- '-dev\.'; then \
        npm config set @org.metadatacenter:registry https://nexus.bmir.stanford.edu/repository/npm-cedar/; \
        cee_package="cedar-embeddable-editor@npm:@org.metadatacenter/cedar-embeddable-editor@${CEDAR_OPENVIEW_CEE_NPM_VERSION}"; \
      else \
        cee_package="cedar-embeddable-editor@${CEDAR_OPENVIEW_CEE_NPM_VERSION}"; \
      fi; \
      npm install --ignore-scripts --no-audit --no-fund --no-save "$cee_package"; \
    fi; \
    test "$(node -p "require('./node_modules/cedar-embeddable-editor/package.json').version")" = "$CEDAR_OPENVIEW_CEE_NPM_VERSION"

FROM nginx:${NGINX_VERSION}@${NGINX_DIGEST}

COPY cedar-build-manifest.json /usr/local/share/cedar-build-manifest.json

ARG CEDAR_BRIDGING_NPM_VERSION

ENV PACKAGE_VERSION=${CEDAR_BRIDGING_NPM_VERSION}
ARG CEDAR_NPM_REGISTRY
ENV CEDAR_NPM_NEXUS_REPO=${CEDAR_NPM_REGISTRY}
ENV PACKAGE_NAME=cedar-bridging-dist

# Add the entry point
ADD scripts/docker-entrypoint.sh /

# Add nginx config
ADD config/*.conf /etc/nginx/conf.d/

# Install runtime utilities without recommended extras and clear apt lists in the same layer
RUN apt-get update && \
    apt-get install -y --no-install-recommends curl jq python3 && \
    rm -rf /var/lib/apt/lists/*

ENV CEDAR_HOME=/srv/cedar
ENV CEDAR_FRONTEND_HOME=${CEDAR_HOME}/${PACKAGE_NAME}/

# Create CEDAR application home directory
RUN mkdir -p ${CEDAR_FRONTEND_HOME}
WORKDIR ${CEDAR_FRONTEND_HOME}

ENV TARBALL=${PACKAGE_NAME}-${PACKAGE_VERSION}.tgz
ENV PACKAGE_URI=${CEDAR_NPM_NEXUS_REPO}/${PACKAGE_NAME}/-/${TARBALL}

RUN echo ${PACKAGE_URI}

# Download and extract the frontend source
RUN set -eux; \
    test -n "$CEDAR_NPM_NEXUS_REPO"; \
    test -n "$CEDAR_BRIDGING_NPM_VERSION"; \
    curl --fail --show-error --location --remote-name "$PACKAGE_URI"; \
    actual_sha="$(sha256sum "$TARBALL" | cut -d' ' -f1)"; \
    train="$(jq -r '.train // empty' /usr/local/share/cedar-build-manifest.json)"; \
    expected_sha="$(jq -r --arg name "$PACKAGE_NAME" --arg version "$PACKAGE_VERSION" '[.packages[]? | select(.name == $name and .version == $version)] | if length == 1 then .[0].tarballSha256 else empty end' /usr/local/share/cedar-build-manifest.json)"; \
    if [ -n "$train" ]; then \
      echo "$expected_sha" | grep -Eq '^[0-9a-f]{64}$'; \
      printf '%s  %s\n' "$expected_sha" "$TARBALL" | sha256sum -c -; \
    else expected_sha="$actual_sha"; fi; \
    printf '%s\n' "$expected_sha" > /usr/local/share/cedar-package-sha256; \
    tar --extract --file "$TARBALL" --directory "$CEDAR_FRONTEND_HOME" --strip 1; \
    rm "$TARBALL"; \
    test "$(jq -r .name package.json)" = "$PACKAGE_NAME"; \
    test "$(jq -r .version package.json)" = "$PACKAGE_VERSION"; \
    source_commit="$(jq -r '.gitHead // empty' package.json)"; \
    [ -n "$source_commit" ] || source_commit="$(curl -fsSL "$CEDAR_NPM_NEXUS_REPO/$PACKAGE_NAME/$PACKAGE_VERSION" | jq -r '.gitHead // empty')"; \
    echo "$source_commit" | grep -Eq '^[0-9a-f]{40}$'; \
    printf '%s\n' "$source_commit" > /usr/local/share/cedar-source-commit

# Bridging's DataCite form loads CEE from /node_modules, but npm excludes node_modules from
# published tarballs. Without this copy the form reports that the editor could not be loaded.
COPY --from=bridging-runtime-assets /runtime-assets/node_modules/cedar-embeddable-editor \
  /srv/cedar/cedar-bridging-dist/node_modules/cedar-embeddable-editor

RUN set -eux; \
    test -s node_modules/cedar-embeddable-editor/cedar-embeddable-editor.host-fonts.js

# nginx runs as the image's own unprivileged user: every vhost listens on a high port, the
# runtime domain configuration writes stay inside the app home, and the pid file moves
# to /tmp because /var/run belongs to root.
RUN sed -i 's|^pid .*|pid /tmp/nginx.pid;|' /etc/nginx/nginx.conf && \
    mkdir -p /log && \
    chown -R nginx:nginx /var/cache/nginx "${CEDAR_HOME}" /log
USER nginx:nginx

EXPOSE 4340

CMD ["nginx", "-g", "daemon off;"]

ENTRYPOINT [ "/docker-entrypoint.sh" ]
