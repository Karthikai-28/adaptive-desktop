#!/usr/bin/env bash
# Build the pinned Phonebox engine, without installing or starting it.
set -Eeuo pipefail
. "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/adaptive-paths.sh"
cd "$ADAPTIVE_REPO"
export DOTNET_CLI_HOME="$ADAPTIVE_REPO/.local/phonebox-dotnet-home"
export NUGET_PACKAGES="$ADAPTIVE_REPO/.local/phonebox-nuget"
export DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_SKIP_FIRST_TIME_EXPERIENCE=1
sdk="$ADAPTIVE_REPO/.local/dotnet10/dotnet"
if [ ! -x "$sdk" ]; then
    python3 "$ADAPTIVE_REPO/scripts/phonebox-sdk.py"
fi
"$sdk" publish third_party/phonebox/agent/PhoneBox.Agent/PhoneBox.Agent.csproj \
    -f net10.0 -c Release -r linux-x64 --self-contained true \
    --configfile third_party/phonebox/NuGet.Config \
    -o "$ADAPTIVE_REPO/dist/phonebox" -p:PublishSingleFile=true
install -m 644 third_party/phonebox/LICENSE dist/phonebox/PHONEBOX-LICENSE.txt
install -m 644 third_party/phonebox/UPSTREAM.json dist/phonebox/UPSTREAM.json
tar -czf dist/adaptive-phonebox-linux-x64.tar.gz -C dist/phonebox .
