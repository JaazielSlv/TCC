#!/bin/bash
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec bash "$DIR/01_coleta/traffic_generator_malicioso.sh" "$@"
