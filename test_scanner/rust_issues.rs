// Test case: Rust patterns that should be flagged.

use std::collections::HashSet;

fn membership_in_loop(items: &[i32], lookup: &Vec<i32>) -> Vec<i32> {
    let mut result = Vec::new();
    for item in items {
        // Vec::contains is O(n); should be HashSet for O(1) lookup.
        if lookup.contains(item) {
            result.push(*item);
        }
    }
    result
}

fn nested_iteration(a: &Vec<i32>, b: &Vec<i32>) -> Vec<(i32, i32)> {
    let mut pairs = Vec::new();
    for x in a {
        for y in b {
            if x == y {
                pairs.push((*x, *y));
            }
        }
    }
    pairs
}

fn clone_in_loop(items: &Vec<String>) -> Vec<String> {
    let mut out = Vec::new();
    for s in items {
        let copied = s.clone();
        out.push(copied);
    }
    out
}
