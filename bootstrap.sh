#!/usr/bin/env bash
# bootstrap.sh
set -e
set -o pipefail
set -x

command -v sponge >/dev/null || { echo "Missing 'sponge'. Please install moreutils." >&2 ; exit 1 ; }
command -v yarn >/dev/null || { echo "Missing 'yarn'. Please install yarn." >&2 ; exit 1 ; }
command -v jq >/dev/null || { echo "Missing 'jq'. Please install jq." >&2 ; exit 1 ; }

export COREPACK_ENABLE_DOWNLOAD_PROMPT=0

YARN_VERSION="$(jq -r '.packageManager // empty | sub("\\+.*$"; "") | sub("^yarn@"; "")' ./package.json)"
YARN_VERSION="${YARN_VERSION:-4.17.0}"
if ! [[ "$YARN_VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  echo "Invalid Yarn version in package.json: $YARN_VERSION" >&2
  exit 1
fi

jq 'del(.packageManager)' ./package.json | sponge ./package.json

rm .yarnrc.yml .yarn -rf

yarn set version "${YARN_VERSION}"

yarn config set nodeLinker node-modules
yarn config set enableScripts false
