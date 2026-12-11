#!/usr/bin/env bash
# Start chiitiler (MapLibre GL Native renderer) for tools/make_thumbnails.py.
#
# Homebrew's node binaries on this machine link against libsimdjson.33,
# which only simdjson 4.6.6 ships; the `opt` symlink points at 5.4.1. Putting
# the older cellar on the fallback library path fixes `node` without
# changing the install.
set -euo pipefail
CHIITILER_DIR="${CHIITILER_DIR:-/tmp/chiitiler}"
PORT="${PORT:-13579}"
LOG="${LOG:-/tmp/chiitiler.log}"

for NV in 24 22 20; do
    [ -x "/opt/homebrew/opt/node@$NV/bin/node" ] &&
        export PATH="/opt/homebrew/opt/node@$NV/bin:$PATH" && break
done
for SJ in /opt/homebrew/Cellar/simdjson/*/lib; do
    [ -e "$SJ/libsimdjson.33.dylib" ] &&
        export DYLD_FALLBACK_LIBRARY_PATH="$SJ:/usr/local/lib:/usr/lib" && break
done

if [ ! -d "$CHIITILER_DIR/node_modules" ]; then
    rm -rf "$CHIITILER_DIR"
    git clone --depth 1 https://github.com/Kanahiro/chiitiler "$CHIITILER_DIR"
    (cd "$CHIITILER_DIR" && npm install --silent)
fi

if curl -s -o /dev/null "http://localhost:$PORT/health"; then
    echo "chiitiler already listening on $PORT"; exit 0
fi

cd "$CHIITILER_DIR"
CHIITILER_PROCESSES=0 nohup npx tsx src/main.ts tile-server \
    --port "$PORT" --cache memory > "$LOG" 2>&1 < /dev/null &
disown
for _ in $(seq 1 60); do
    curl -s -o /dev/null "http://localhost:$PORT/health" && break
    sleep 1
done
curl -s -o /dev/null -w "health=%{http_code}\n" "http://localhost:$PORT/health"
