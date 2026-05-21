// Regression: Future.wait + .map is the *correct* idiom, not the anti-pattern.
// None of these lines should emit io-or-query-in-loop or nested-or-callback-loop.

class GatherDemo {
  Future<void> parallelFetch(List<String> urls) async {
    // Parallel: fetch all urls concurrently. Should NOT be flagged.
    final results = await Future.wait(urls.map((u) => fetchOne(u)));
    print(results);
  }

  Future<String> fetchOne(String url) async => url;
}
