#!/usr/bin/env bash
set -uo pipefail

echo "== Docker Hub API: moqdev/moq tags =="
curl -s -m 12 "https://hub.docker.com/v2/repositories/moqdev/moq/tags?page_size=5" | head -c 800
echo
echo

for reg in docker.m.daocloud.io docker.1ms.run docker.xuanyuan.me; do
  echo "== $reg /v2/moqdev/moq/manifests/latest =="
  code=$(curl -s -o /dev/null -w '%{http_code}' -m 12 \
    -H 'Accept: application/vnd.docker.distribution.manifest.v2+json, application/vnd.oci.image.index.v1+json' \
    "https://$reg/v2/moqdev/moq/manifests/latest" 2>/dev/null || true)
  echo "${code:-000}  $reg"
done
