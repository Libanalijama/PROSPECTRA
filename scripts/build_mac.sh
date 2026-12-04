#!/bin/bash
# Usage: scripts/build_mac.sh [destination directory]
set -euo pipefail
project=$(cd "$(dirname "$0")/.." && pwd)
dest=${1:-"$project/dist"}
mkdir -p "$dest"
dest=$(cd "$dest" && pwd)
app="$dest/PROSPECTRA.app"
if [[ -e "$app" ]]; then
  echo "An app already exists at $app. Choose a fresh build directory." >&2
  exit 1
fi
if [[ $(uname -sm) != "Darwin arm64" ]]; then
  echo "This build target requires an Apple Silicon Mac." >&2
  exit 1
fi
stage=$(mktemp -d "$dest/.prospectra-build.XXXXXX")
trap 'rm -rf "$stage"' EXIT
runtime_archive=${PROSPECTRA_PYTHON_ARCHIVE:-"$stage/python.tar.gz"}
if [[ ! -f "$runtime_archive" ]]; then
  curl -fLS --retry 2 -o "$runtime_archive" 'https://github.com/astral-sh/python-build-standalone/releases/download/20261201/cpython-3.13.18%2B20261201-aarch64-apple-darwin-install_only_stripped.tar.gz'
fi
expected=268742d897c489ab565f7d6d00079ddf27cf5960abae4901dfb9abe51a774474
actual=$(shasum -a 256 "$runtime_archive" | awk '{print $1}')
[[ "$actual" == "$expected" ]] || { echo 'Python archive checksum mismatch.' >&2; exit 1; }
bundle="$stage/PROSPECTRA.app"
resources="$bundle/Contents/Resources"
mkdir -p "$bundle/Contents/MacOS" "$resources/service/web" "$stage/Prospectra.iconset"
cp "$project/mac/Info.plist" "$bundle/Contents/Info.plist"
cp -R "$project/mac/runtime-notices" "$resources/Runtime notices"
# Copy only shipping service code, web assets, and the standard library.
for name in app.py local_service.py jobs.py workspace.py contact_data.py demo_sources.py source_guide.py firecrawl_reader.py research_agent.py web_discovery.py fetch_public_pages.py analyse_pilot.py page_reader.py people_finder.py; do
  cp "$project/$name" "$resources/service/"
done
cp "$project"/web/{index.html,app.js,style.css} "$resources/service/web/"
tar -xzf "$runtime_archive" -C "$resources" --exclude '*/site-packages/*' --exclude '*/__pycache__/*' 'python/bin/python3.13' 'python/lib/libpython3.13.dylib' 'python/lib/python3.13'
clang -Os -Wall -fobjc-arc -mmacosx-version-min=13.0 -framework Cocoa -framework WebKit "$project/mac/Prospectra.m" -o "$bundle/Contents/MacOS/PROSPECTRA"
swiftc -parse-as-library -O -target arm64-apple-macos13.0 -Xlinker -weak_framework -Xlinker FoundationModels   "$project/mac/ResearchPlanner.swift" -o "$resources/ResearchPlanner"
swift "$project/mac/make_icon.swift" "$stage/Prospectra.iconset"
iconutil -c icns "$stage/Prospectra.iconset" -o "$resources/Prospectra.icns"
# The runtime ships with upstream signatures. Re-seal the final app for local distribution.
codesign --force --deep --sign - "$bundle"
codesign --verify --strict --deep "$bundle"
(cd "$resources/service" && "$resources/python/bin/python3.13" -B -E -s -c 'import app, ssl, sqlite3')
mv "$bundle" "$app"
echo "$app"
