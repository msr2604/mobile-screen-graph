import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

class EditNoteScreen extends StatelessWidget {
  const EditNoteScreen({super.key, this.id});
  final String? id;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Edit note')),
        body: TextButton(onPressed: () => context.pop(), child: const Text('Save')),
      );
}
