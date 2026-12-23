#!/usr/bin/env bash
set -uo pipefail

for reg in \
  docker.1panel.live \
  hub.rat.dev \
  docker.rainbond.cc \
  dockerpull.com \
  docker.anyhub.us.kg \
  docker.chenby.cn \
  docker.hpcloud.cloud \
  docker.unsee.tech \
  docker.1panel.top \
  docker.anye.moe \
  dockerproxy.net
do
  code=$(curl -4 -s -o /dev/null -w '%{http_code}' -m 8 \
    -H 'Accept: application/vnd.docker.distribution.manifest.v2+json, application/vnd.oci.image.index.v1+json' \
    "https://$reg/v2/moqdev/moq/manifests/latest" 2>/dev/null || true)
  printf "%-24s %s\n" "$reg" "${code:-000}"
done
