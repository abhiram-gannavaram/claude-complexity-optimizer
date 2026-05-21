# Test case: membership checks and sort in loop

def membership_in_loop(items, lookup):
    result = []
    for item in items:
        if item in lookup:
            result.append(item)
    return result

def sort_in_loop(data):
    processed = []
    for chunk in data:
        chunk = sorted(chunk)
        processed.append(chunk)
    return processed

def repeated_filter(items, condition):
    out = []
    for batch in items:
        out.extend(filter(condition, batch))
    return out

def query_in_loop(ids):
    results = []
    for id in ids:
        cursor.execute("SELECT * FROM users WHERE id = ?", (id,))
        results.append(cursor.fetchone())
    return results
