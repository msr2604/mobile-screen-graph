"""What mobile-screen-graph needs to know about an app: its platform, how its screens are
built (its framework), where its code sits in the repository, and its reviewed scope
rules. Nothing else: no store ids, no package names, no account details."""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from mobile_screen_graph.errors import SetupError


class Platform(StrEnum):
    ANDROID = "android"
    IOS = "ios"

    @property
    def label(self) -> str:
        return {"android": "Android", "ios": "iOS"}[self.value]


class Framework(StrEnum):
    """How an app's screens are built: which toolkit readers count them. `native` is the
    platform's own toolkits together: views and Compose on Android, UIKit and SwiftUI on
    iOS."""

    NATIVE = "native"
    NATIVE_VIEWS = "native-views"
    NATIVE_COMPOSE = "native-compose"
    UIKIT = "uikit"
    SWIFTUI = "swiftui"
    FLUTTER = "flutter"
    REACT_NATIVE = "react-native"
    COMPOSE_MULTIPLATFORM = "compose-multiplatform"

    @classmethod
    def parse(cls, value: object, where: str = "app", label: str = "?") -> "Framework":
        """A framework as written by a person. Case, spaces and underscores do not count
        ("React Native", "react_native"); anything else is an error naming the choices."""
        written = "-".join(str(value).strip().lower().replace("_", " ").split())
        try:
            return cls(written)
        except ValueError:
            allowed = ", ".join(f.value for f in cls)
            raise SetupError(f"{where}: app {label!r} has framework {value!r}; allowed: "
                             f"{allowed}") from None


@dataclass(frozen=True, slots=True)
class ScopeRule:
    """A reviewed, app-specific scope rule: screens or paths whose name matches `pattern`
    (a path's name is "Source -> Destination") are given `scope` (in, sign_in, internal,
    unlinked, safety or unseen), for the reason `why`. It wins over the built-in rules, so
    `in` puts back a screen a built-in name rule took out."""

    pattern: str
    scope: str
    why: str


@dataclass(frozen=True, slots=True)
class App:
    """The app to count. Any object with these four attributes will do (a caller's own
    app record, for example): `analyze` reads nothing else."""

    id: str
    framework: Framework
    source_subdir: str = ""
    scope_rule: Sequence[ScopeRule] = ()
