#!/bin/sh
# Makes lame.wasm from LAME 3.100's own source. Only needed to check or change it: the result is in the repo.
# Needs emscripten (Ubuntu's 3.1.6 made the one in here), curl and tar.
set -e
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
curl -sSfLO http://archive.ubuntu.com/ubuntu/pool/main/l/lame/lame_3.100.orig.tar.gz
echo "ddfe36cab873794038ae2c1210557ad34857a4b6bdc515785d1da9e175b1da1e  lame_3.100.orig.tar.gz" | sha256sum -c -
tar xzf lame_3.100.orig.tar.gz
cd lame-3.100
cat > config.h <<'H'
#define STDC_HEADERS 1
#define HAVE_STDINT_H 1
#define HAVE_LIMITS_H 1
#define HAVE_STRCHR 1
#define HAVE_MEMCPY 1
#define PROTOTYPES 1
#define TAKEHIRO_IEEE754_HACK 1
#define USE_FAST_LOG 1
#define PACKAGE "lame"
#define VERSION "3.100"
#include <stdint.h>
typedef float ieee754_float32_t;
typedef double ieee754_float64_t;
typedef long double ieee854_float80_t;
H
emcc -O3 -DHAVE_CONFIG_H -I. -Iinclude -Ilibmp3lame -Impglib -w libmp3lame/*.c "$here/encoder.c" \
    -s STANDALONE_WASM=1 --no-entry -s INITIAL_MEMORY=16777216 -s ALLOW_MEMORY_GROWTH=1 -s FILESYSTEM=0 -o "$work/lame.wasm"
cp "$work/lame.wasm" "$here/lame.wasm"
cp COPYING "$here/LAME_LICENSE"
ls -l "$here/lame.wasm"
