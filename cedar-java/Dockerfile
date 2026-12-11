FROM eclipse-temurin:17.0.21.1_2-jre-ubi9-minimal@sha256:3c470001938a137c1d8301c85d43426e362645310b7dbcf188b30804d1592a43

# Runtime only. Maven — and the full JDK its RPM drags in — lives in the throwaway jar-fetch
# stage of each consumer's build, never in a served image. Nothing the entrypoints, wait
# scripts, or Compose health checks run needs the bsdtar/unzip/wget/jq/nc set this image used
# to carry; the health checks use the base's own curl.
RUN microdnf -y update && microdnf clean all

# Java 17 still derives file.encoding from the locale, and this base declares none — so on a
# POSIX/C-locale host every non-ASCII character in a request body decoded through a default-charset
# reader became U+FFFD before it was stored. The application pins UTF-8 at each site it controls;
# this closes the same hole for anything that reads the platform default.
ENV LANG=C.UTF-8 \
    LC_ALL=C.UTF-8
