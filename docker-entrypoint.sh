#!/bin/sh
set -eu

data_dir="${FORENSICS_DATA_DIR:-/var/data}"
mkdir -p "$data_dir"
chown app:app "$data_dir"
exec gosu app "$@"
