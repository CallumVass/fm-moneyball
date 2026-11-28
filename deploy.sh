#!/usr/bin/env bash
# Builds the plugin and copies it into the game.
#
# The exporter is hot reloaded: run this while FM is open and the loader picks up the new
# build within a second. Only a change to the loader itself needs the game restarted.
set -euo pipefail
GAME_DIR="${GAME_DIR:-/mnt/c/Program Files (x86)/Steam/steamapps/common/Football Manager 27}"
ROOT="$(cd "$(dirname "$0")" && pwd)"
PLUGINS="$GAME_DIR/BepInEx/plugins/FmMoneyball"
LOGIC="$GAME_DIR/BepInEx/fm-moneyball"

dotnet build "$ROOT/loader" -c Release -p:GameDir="$GAME_DIR" --nologo -v quiet
dotnet build "$ROOT/exporter" -c Release -p:GameDir="$GAME_DIR" --nologo -v quiet
mkdir -p "$PLUGINS" "$LOGIC"

# Versions before the loader existed put the exporter in the plugins folder; it must not load twice.
if [ -e "$PLUGINS/FmMoneyball.Exporter.dll" ] && ! rm -f "$PLUGINS/FmMoneyball.Exporter.dll" 2>/dev/null; then
  echo "Old exporter is still locked by the game. Quit FM and run this again."
  exit 1
fi

cp "$ROOT/exporter/bin/Release/net6.0/FmMoneyball.Exporter.dll" "$LOGIC/"
echo "Exporter deployed (hot reloads if FM is running)."

LOADER="$ROOT/loader/bin/Release/net6.0/FmMoneyball.Loader.dll"
if ! cmp -s "$LOADER" "$PLUGINS/FmMoneyball.Loader.dll" 2>/dev/null; then
  if cp "$LOADER" "$PLUGINS/" 2>/dev/null; then
    echo "Loader deployed. It takes effect the next time FM starts."
  else
    echo "Loader changed but is locked by the game. Quit FM and run this again."
    exit 1
  fi
fi
