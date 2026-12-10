import 'package:go_router/go_router.dart';

import 'routes.dart';
import 'screens/edit.dart';
import 'screens/home.dart';
import 'screens/note.dart';
import 'screens/search.dart';
import 'screens/settings.dart';

const maxResults = 20;

final router = GoRouter(
  initialLocation: Routes.home,
  routes: <RouteBase>[
    GoRoute(
      path: Routes.home,
      builder: (context, state) => const HomeScreen(),
      routes: [
        GoRoute(
          path: 'search',
          builder: (context, state) => SearchScreen(limit: maxResults > 10 ? 10 : maxResults),
        ),
      ],
    ),
    GoRoute(
      path: Routes.note,
      builder: (context, state) => NoteScreen(id: state.pathParameters['id']!),
    ),
    GoRoute(path: Routes.newNote, builder: (context, state) => const EditNoteScreen()),
    GoRoute(path: Routes.settings, builder: (context, state) => const SettingsScreen()),
  ],
);
