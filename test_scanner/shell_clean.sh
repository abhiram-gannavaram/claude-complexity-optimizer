#!/usr/bin/env bash
# Test case: shell script with cached subprocess and builtin-only loop body.

# Subprocess result cached BEFORE the loop, not inside it.
all_logs=$(git log --oneline -100)

for branch in main develop release; do
    echo "Processing $branch"
    if [[ -n "$branch" ]]; then
        echo "Non-empty branch"
    fi
done

# Loop body uses only builtins (echo, read, [[ ]]).
counter=0
while [[ $counter -lt 10 ]]; do
    echo "Counter: $counter"
    counter=$((counter + 1))
done
