#!/usr/bin/env sh
set -eu
ENGINE="${ZHONG_CONTAINER_ENGINE:-}"
if [ -z "$ENGINE" ]; then
  if command -v podman >/dev/null 2>&1; then ENGINE=podman
  elif command -v docker >/dev/null 2>&1; then ENGINE=docker
  else echo "需要 Docker 或 Podman" >&2; exit 1
  fi
fi
"$ENGINE" build -f runtime/container/Dockerfile -t zhong-vm:local .
