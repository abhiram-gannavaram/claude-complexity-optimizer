"""Regression cases for Python set/dict-aware membership suppression.

None of the functions below should produce membership-in-loop findings,
even though they all use `in` inside a loop. The right-hand sides are
all O(1) lookups.

These cases all have at least 3 body lines so the trivial-loop fallback
is NOT what is suppressing them — the AST `known_sets` tracking and
set-like-name detection are what must do the work.
"""


def known_set_from_call(items, raw_lookup):
    # Built from set(...) — should be tracked.
    lookup = set(raw_lookup)
    result = []
    for item in items:
        if item in lookup:
            result.append(item)
            result.append(item * 2)
            result.append(item + 1)
    return result


def known_set_from_literal(items):
    allowed = {"a", "b", "c"}
    result = []
    for item in items:
        if item in allowed:
            result.append(item)
            result.append(item.upper())
            result.append(item.lower())
    return result


def known_dict_from_call(items, raw_pairs):
    index = dict(raw_pairs)
    out = []
    for item in items:
        if item in index:
            out.append(index[item])
            out.append(item)
            out.append(item * 2)
    return out


def snake_case_set_param(items, lookup_set):
    # `lookup_set` ends with `_set` — should be treated as O(1).
    result = []
    for item in items:
        if item in lookup_set:
            result.append(item)
            result.append(item * 2)
            result.append(item + 1)
    return result


def snake_case_map_param(items, id_map):
    out = []
    for item in items:
        if item in id_map:
            out.append(id_map[item])
            out.append(item)
            out.append(item * 2)
    return out


def literal_set_inline(items):
    # Right side is a literal set — always O(1) lookup.
    out = []
    for item in items:
        if item in {1, 2, 3, 4, 5}:
            out.append(item)
            out.append(item + 1)
            out.append(item * 2)
    return out
