import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

class SearchScreen extends StatelessWidget {
  const SearchScreen({super.key, required this.limit});
  final int limit;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Search')),
        body: ListView.builder(
          itemCount: limit,
          itemBuilder: (context, i) =>
              ListTile(title: Text('Result $i'), onTap: () => context.push('/note/${i + 1}')),
        ),
      );
}
