FROM mcr.microsoft.com/devcontainers/python:3.15@sha256:6e261c4a01a94ab86485a6b9d08083c3e968ea51440c0c24b6efaa771c33312d

COPY .kaitai-version .kaitai-debian-sha256 /tmp/
RUN set -eux; \
    version="$(cat /tmp/.kaitai-version)"; \
    checksum="$(cat /tmp/.kaitai-debian-sha256)"; \
    package="kaitai-struct-compiler_${version}_all.deb"; \
    path="/tmp/$package"; \
    curl --fail --location --silent --show-error --retry 3 --retry-all-errors \
      "https://github.com/kaitai-io/kaitai_struct_compiler/releases/download/$version/$package" \
      --output "$path"; \
    printf '%s  %s\n' "$checksum" "$path" | sha256sum --check --strict -; \
    apt-get update; \
    apt-get install --yes "$path"; \
    rm -f "$path" /tmp/.kaitai-version /tmp/.kaitai-debian-sha256
