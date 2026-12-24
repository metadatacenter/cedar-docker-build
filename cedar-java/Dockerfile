FROM eclipse-temurin:21.0.13.1_2-jre-ubi9-minimal@sha256:f59cd3fc8b72422354dc7d18371360e07eed9bd9848625003544d2605454a44f

# Runtime only. Maven — and the full JDK its RPM drags in — lives in the throwaway jar-fetch
# stage of each consumer's build, never in a served image. Nothing the entrypoints, wait
# scripts, or Compose health checks run needs the bsdtar/unzip/wget/jq/nc set this image used
# to carry; the health checks use the base's own curl.
RUN microdnf -y update && microdnf clean all

# Java 21 decodes file contents and request bodies as UTF-8 whatever the locale. It still takes the
# encoding of file names and of standard output from the locale, and this base declares none, so a
# non-ASCII character in either would be lost.
ENV LANG=C.UTF-8 \
    LC_ALL=C.UTF-8
