#!/bin/bash
set -u
R=/mnt/c/cluster/prompt-coach
mkdir -p "$R/data-smoke/clean" "$R/data-smoke/teacher"
cp -u "$R"/data/clean/*.jsonl "$R/data-smoke/clean/"
[ -f "$R/data/teacher/cache.jsonl" ] && cp -u "$R/data/teacher/cache.jsonl" "$R/data-smoke/teacher/"
echo "SMOKE_PREP ok $(wc -l < "$R/data-smoke/clean/prompts.jsonl") prompts"
