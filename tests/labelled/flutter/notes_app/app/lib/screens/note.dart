import 'package:flutter/material.dart';

import 'edit.dart';

class NoteScreen extends StatelessWidget {
  const NoteScreen({super.key, required this.id});
  final String id;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Note')),
        floatingActionButton: FloatingActionButton(
          onPressed: () => Navigator.push(
              context, MaterialPageRoute(builder: (_) => EditNoteScreen(id: id))),
          child: const Icon(Icons.edit),
        ),
      );
}
