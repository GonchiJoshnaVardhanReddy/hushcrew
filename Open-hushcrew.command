#!/bin/sh
cd "$(dirname "$0")" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
  echo "Install Python 3.12 from python.org and open this file again."
  exit 1
fi
python3 start.py
