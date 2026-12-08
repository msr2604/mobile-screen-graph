"""The one error mobile-screen-graph raises on purpose."""


class SetupError(Exception):
    """The setup is wrong or incomplete: an unknown framework, a source folder that cannot
    be read, a repository that cannot be cloned."""
