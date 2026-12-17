#!/bin/bash
set -e
cd /d/CSE
rm -rf /d/CSE/hc-trace-data
"/d/CSE/handcode-win32-x64/HandCode.exe" \
  --user-data-dir=/d/CSE/hc-trace-data \
  --extensions-dir=/d/CSE/hc-trace-data/extensions \
  --log trace \
  --disable-gpu \
  --no-sandbox \
  /d/CSE/hc-test > /d/CSE/hc-trace.log 2>&1 &
echo "pid=$!"
