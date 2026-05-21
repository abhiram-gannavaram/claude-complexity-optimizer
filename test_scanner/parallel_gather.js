// Regression: Promise.all + .map is the *correct* idiom, not the anti-pattern.
// None of these lines should emit io-or-query-in-loop or nested-or-callback-loop.

async function parallelFetch(urls) {
    const results = await Promise.all(urls.map(u => fetch(u)));
    return results;
}

async function parallelSettled(urls) {
    const results = await Promise.allSettled(urls.map(u => fetch(u)));
    return results;
}
