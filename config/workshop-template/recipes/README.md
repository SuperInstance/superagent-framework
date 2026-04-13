# Recipes

Saved commands and workflows for common tasks.

## Purpose
Recipes are reusable command sequences that automate frequent
workshop operations. They save agent time and ensure consistency.

## Recipe Format
Each recipe is a shell script or Python script with:
- A clear name describing what it does
- Required arguments documented in the header
- Idempotent behavior (safe to run multiple times)

## Example
```bash
#!/usr/bin/env bash
# Recipe: build-all-compilers
# Description: Build all custom compilers in the workshop
set -euo pipefail
for dir in ../compilers/*/; do
    echo "Building $(basename $dir)..."
    (cd "$dir" && make build)
done
```
