#!/bin/sh
# Download (first start) or verify the weights, then work through the queue one song at a time.
set -e
python scripts/fetch_weights.py
exec huey_consumer tartal.api.tasks.huey -k thread -w 1
