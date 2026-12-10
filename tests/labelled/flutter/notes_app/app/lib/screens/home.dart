import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

import '../routes.dart';

enum Filter { all, home, work }

class HomeScreen extends StatelessWidget {
  const HomeScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Notes'), actions: [
        IconButton(icon: const Icon(Icons.search), onPressed: () => context.go('/search')),
        IconButton(
            icon: const Icon(Icons.settings), onPressed: () => context.push(Routes.settings)),
      ]),
      body: ListView(children: [for (final id in ids(Filter.all)) NoteTile(id: id)]),
      floatingActionButton: FloatingActionButton(
        onPressed: () => context.push(Routes.newNote),
        child: const Icon(Icons.add),
      ),
    );
  }

  List<String> ids(Filter filter) {
    switch (filter) {
      case Filter.home:
        return ['1'];
      default:
        return ['1', '2'];
    }
  }
}

class NoteTile extends StatelessWidget {
  const NoteTile({super.key, required this.id});
  final String id;

  @override
  Widget build(BuildContext context) =>
      ListTile(title: Text('Note $id'), onTap: () => context.push('/note/$id'));
}
