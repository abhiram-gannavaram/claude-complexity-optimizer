# Edge cases: no issues

def simple_function(x):
    return x * 2

# Single loop, no nesting
def single_loop(items):
    result = []
    for item in items:
        result.append(item * 2)
    return result

# List comprehension (no explicit loop in AST the same way)
def list_comp(items):
    return [x * 2 for x in items]

# Generator expression
def gen_exp(items):
    return (x * 2 for x in items)

# Sort outside loop
def sort_once(data):
    sorted_data = sorted(data)
    for item in sorted_data:
        print(item)
    return sorted_data

# `sorted(...)` as the iter of a for-loop is sort-ONCE, not sort-in-loop.
def sorted_as_iter(items):
    out = []
    for x in sorted(items):
        out.append(x * 2)
        out.append(x + 1)
        out.append(x)
    return out

# `sorted(...)` as the source of a comprehension is also sort-once.
def sorted_in_comprehension(items):
    return [str(x) for x in sorted(items)]

# Membership outside loop
def membership_outside(items, lookup):
    lookup_set = set(lookup)
    for item in items:
        if item in lookup_set:
            print(item)
