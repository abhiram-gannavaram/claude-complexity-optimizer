# False positive test cases

def str_find_in_loop(texts):
    for text in texts:
        idx = text.find("needle")
        print(idx)

def list_find_in_loop(items):
    for item in items:
        idx = item.find(42)
        print(idx)

def dict_select_in_loop(rows):
    for row in rows:
        result = row.select("column")
        print(result)

def chained_array_methods(items):
    # These should not be flagged as nested loops
    filtered = items.filter(lambda x: x > 0)
    mapped = filtered.map(lambda x: x * 2)
    reduced = mapped.reduce(lambda a, b: a + b, 0)
    return reduced

def set_membership(items, lookup_set):
    for item in items:
        if item in lookup_set:
            print(item)
