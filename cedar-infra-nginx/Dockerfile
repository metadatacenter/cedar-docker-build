# check=skip=InvalidDefaultArgInFrom
# The official nginx image, which is what the five other frontend images already use. This used to
# install nginx from nginx.org on debian:bullseye-slim, fetching the repository signing key from a
# keyserver by fingerprint. nginx rotated that key to 2FD21310B49F6B46 and the build broke: apt
# rejected the repository as unsigned. Pinning a key upstream rotates is the underlying problem, so
# take the image upstream already builds from the same sources.
#
# The four dynamic modules the old block installed - xslt, geoip, image-filter and njs - are not
# used: there is no load_module anywhere in config/, and module-geo.inc.conf uses the core `geo`
# directive (ngx_http_geo_module, built in), not the geoip module. The nginx user at uid/gid 101,
# the access and error log symlinks to stdout and stderr, and STOPSIGNAL SIGQUIT all come with the
# official image.
ARG NGINX_VERSION
ARG NGINX_DIGEST
FROM nginx:${NGINX_VERSION}@${NGINX_DIGEST}

COPY scripts/docker-entrypoint.sh /

# Add nginx config
ADD config/*.conf /etc/nginx/conf.d/

# Add nginx ssl, security-header, and path-hardening includes
RUN mkdir -pv "/etc/nginx/cedar/inc/"
ADD config/inc/*.conf /etc/nginx/cedar/inc/

# Add 502 error file
RUN mkdir -pv "/etc/nginx/cedar/static/errors/"
ADD config/errors/502.json /etc/nginx/cedar/static/errors/

# Set up log folder
ENV LOGDIR=/etc/nginx/log
RUN mkdir -pv "${LOGDIR}"
VOLUME "${LOGDIR}"

# Set up volume for certificates
VOLUME /usr/local/etc/certificates

# Run nginx as the image's own unprivileged user (uid/gid 101): vhosts listen on
# 8080/8443, the pid file moves to /tmp because /run belongs to root, the stock
# port-80 default.conf is removed, and the directories the entrypoint updates at
# startup belong to nginx:nginx.
RUN rm -f /etc/nginx/conf.d/default.conf && \
    sed -i 's|^user .*|# user directive omitted for unprivileged master|' /etc/nginx/nginx.conf && \
    sed -i 's|^pid .*|pid /tmp/nginx.pid;|' /etc/nginx/nginx.conf && \
    chown -R nginx:nginx /var/cache/nginx /etc/nginx/conf.d /etc/nginx/cedar/inc "${LOGDIR}"

USER nginx:nginx

WORKDIR /etc/nginx

EXPOSE 8080 8443

CMD ["nginx", "-g", "daemon off;"]

ENTRYPOINT [ "/docker-entrypoint.sh" ]
