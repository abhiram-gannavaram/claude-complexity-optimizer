// Test case: Dart / Flutter patterns that should be flagged.

import 'package:flutter/material.dart';

class Example extends StatefulWidget {
  @override
  State<Example> createState() => _ExampleState();
}

class _ExampleState extends State<Example> {
  List<String> items = [];

  Future<void> loadAll(List<String> urls) async {
    // await inside a for loop serializes requests; should use Future.wait.
    for (final url in urls) {
      final response = await fetchData(url);
      items.add(response);
    }
  }

  void rebuildEach(List<String> data) {
    // setState inside a loop triggers redundant widget rebuilds.
    for (final entry in data) {
      setState(() {
        items.add(entry);
      });
    }
  }

  Future<String> fetchData(String url) async {
    return Future.value(url);
  }

  @override
  Widget build(BuildContext context) {
    return Container();
  }
}
