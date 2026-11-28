#!/usr/bin/env bash
# Start the report web app. It reads the game's export folder and updates after each F10/F11/F6.
cd "$(dirname "$0")" && exec python3 -m analysis serve "$@"
