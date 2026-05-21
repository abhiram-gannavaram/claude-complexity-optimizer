# Test case: nested loops

def nested_example(items, targets):
    results = []
    for i in items:
        for j in targets:
            if i == j:
                results.append((i, j))
    return results

def deeply_nested(items):
    count = 0
    for a in items:
        for b in items:
            for c in items:
                count += 1
    return count
