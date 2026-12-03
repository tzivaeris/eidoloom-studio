#!/bin/sh
# Builds the package and uploads it to the company's package registry.
set -e
cd "$(dirname "$0")"
VERSION="$(cat VERSION)"
NAME="tinyparse-$VERSION.tgz"
tar czf "/tmp/$NAME" tinyparse.py VERSION CHANGELOG.md
curl -sS --fail -X PUT --data-binary "@/tmp/$NAME" "https://packages.example.org/upload/$NAME"
echo "Published tinyparse $VERSION"
