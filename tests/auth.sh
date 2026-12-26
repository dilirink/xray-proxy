#!/usr/bin/env bash
# Run from the project directory. Each test container has its own temporary state.
set -euo pipefail

image=$(docker build -q -f docker/Dockerfile .)
tmp=$(mktemp -d)
container=
cleanup() {
  if [[ -n "$container" ]]; then docker stop "$container" >/dev/null; fi
  rm -f "$tmp/cookies" "$tmp/body"
  rmdir "$tmp"
}
trap cleanup EXIT

for setting in PANEL_PASSWORD= PANEL_PASSWORD=replace-with-long-random-password PANEL_AUTH_ENABLED=invalid; do
  if output=$(docker run --network none --rm --entrypoint python3 -e "$setting" "$image" -c 'import panel' 2>&1); then
    echo "Unexpected startup with $setting" >&2
    exit 1
  fi
  [[ "$output" == *"${setting%%=*}"* ]] || { echo "$output" >&2; exit 1; }
done

start_panel() {
  if [[ -n "$container" ]]; then docker stop "$container" >/dev/null; fi
  container=$(docker run --rm -d -p 127.0.0.1::8084 "$@" "$image")
  base="http://$(docker port "$container" 8084/tcp)"
  curl --noproxy '*' -fsS --retry 5 --retry-connrefused --retry-delay 1 "$base/health" >/dev/null
}

check() {
  local expected=$1 path=$2 code
  shift 2
  code=$(curl --noproxy '*' -sS -o "$tmp/body" -w '%{http_code}' \
    -H 'Content-Type: application/json' -H "X-Panel-Request: ${request_header-1}" "$@" "$base/api/$path")
  if [[ "$code" != "$expected" ]]; then
    echo "$path returned $code, expected $expected" >&2
    exit 1
  fi
}

login='{"username":"admin","password":"test-only"}'
start_panel -e PANEL_PASSWORD=test-only
check 401 state
check 401 disconnect -d '{}'
check 401 login -d '{}'
check 200 login -c "$tmp/cookies" -d "$login"
grep -q '"animation": true' "$tmp/body"
check 200 state -b "$tmp/cookies"
check 200 logout -b "$tmp/cookies" -d '{}'
check 401 state -b "$tmp/cookies"

start_panel -e PANEL_AUTH_ENABLED=false
check 200 state
grep -q '"authEnabled": false' "$tmp/body"
check 200 disconnect -d '{}'
request_header='' check 403 disconnect -d '{}'
check 404 login -d "$login"

start_panel -e PANEL_PASSWORD=test-only -e PANEL_LOGIN_ANIMATION=false
check 401 state
check 200 login -d "$login"
grep -q '"animation": false' "$tmp/body"
echo 'Panel authentication checks passed.'
