#!/usr/bin/env bash
# Test case: shell scripts with subprocess-in-loop and nested loops.

# subprocess in a for loop (command substitution)
for branch in main develop release; do
    log=$(git log --oneline "$branch" | head -20)
    echo "$log"
done

# subprocess in a while loop (external grep call)
while read -r line; do
    matched=$(grep "ERROR" "$line")
    echo "$matched"
done < files.txt

# Nested for loops
for repo in repo1 repo2 repo3; do
    for branch in main develop; do
        echo "$repo $branch"
    done
done
