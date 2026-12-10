"""How sure each path is, how it opens its screen, and what sets it off: read from the
lines of code around each of its sites, the same way for every toolkit.

- certainty: `call` when a navigation call shows the screen on the site's line or in the
  few lines after it (`let vc = X()` then `present(vc)`), else `reference`. The lines
  after it count only up to the end of its function or a line naming another screen: a
  call there shows that screen, not this one.
  A screen kept in a variable (`let vc = X()`) is followed to the call that shows it, up
  to the end of the function.
- how: `push` (opens on top), `replace` (takes the current screen's place), `modal` (a
  sheet, dialog or popover over it), `tab` (a tab, drawer or page next to it), `embed`
  (drawn inside the current screen), `start` (the host app shows another toolkit's first
  screen).
- trigger: `tap` (a button, row or link), `menu` (a menu or toolbar item), `automatic`
  (when a screen opens or loads), `link` (a deep link, URL or notification), read from
  the lines above the site up to the function that holds it.

Patterns, not a compiler: a label that cannot be told is left empty, never guessed.
"""

import re
from pathlib import Path

from mobile_screen_graph.code import lines_of, strip_comments
from mobile_screen_graph.model import Certainty, SourcePath

AFTER = 6           # lines after a site where the call that shows its screen may be
FOLLOW = 40         # lines after a site where a variable holding its screen may be shown
BEFORE = 12         # lines above a site that may say what sets it off
HOST_SITE = "(navigation start destination)"

_HOW: list[tuple[str, re.Pattern[str]]] = [
    ("replace", re.compile(
        r"pushReplacement|pushAndRemoveUntil|popAndPush|"
        r"(?:[Nn]av\w*|[Rr]outer|[Tt]ransaction(?:\(\))?|ft)\s*[?!]?\.replace\(|"
        r"^\s*[?!]?\.replace\(|\.replace\(\s*(?:android\.)?R\.id|"
        r"\.replace\(\s*\w*[Cc]ontainer|replaceAll\(\s*\[|"
        r"Get\.off|GoRouter\.of\([^)]*\)\s*\.go\b|context\.go\(|router\.go\(|setRoot|"
        r"rootViewController\s*=|setViewControllers|popUpTo|FLAG_ACTIVITY_CLEAR|"
        r"navigateAndReset|\.reset\(|resetTo")),
    ("modal", re.compile(
        r"\bpresent\(|\.sheet\(|fullScreenCover|popover|showDialog|showModalBottomSheet|"
        r"showCupertinoModalPopup|\bshowModal|"
        r"\.show\(\s*(?:supportFragmentManager|childFragmentManager|parentFragmentManager|"
        r"fragmentManager)|modalPresentationStyle|presentModal|Navigation\.showModal|"
        r"\bmodal\b|SheetContents|[Ss]heet\(|\w*(?:Dialog|Sheet)\w*\.show\(|showBottomSheet")),
    ("embed", re.compile(
        r"addChild\w*\(|\.embed\w*\(|didMove\(toParent|addChildViewController|"
        r"\.add\(\s*R\.id\.\w*(?:container|frame)\w*")),
    ("tab", re.compile(
        r"\bTab\.Screen|tabBarItem|TabView|viewControllers\s*=|\bTabs?\b|\btab:|"
        r"[Dd]rawer|ViewPager|FragmentStateAdapter|BottomNavigation|NavigationBar\(|"
        r"createBottomTabNavigator|createMaterialTopTabNavigator|IndexedStack")),
    ("push", re.compile(
        r"startActivity|\bIntent\(|\.navigate\w*\(|navController|\.push\w*\(|"
        r"pushViewController|show\(\s*\w+\s*,\s*sender|performSegue|NavigationLink|"
        r"navigationDestination|MaterialPageRoute|CupertinoPageRoute|PageRouteBuilder|"
        r"\bGet\.to|\.go\w*\(|backStack\.add|appendNavEntry|pushNavEntry|\.append\(\s*\.|"
        r"addFragment|beginTransaction|\.add\(\s*R\.id|Navigation\.push|\bscreen:|"
        r"component:|\bnavigate\(|jumpTo|\.open\w*\(|[Ll]auncher\w*\s*[?!]?\.launch\(|"
        r"\.launch\(\s*(?:Intent\(|\w+\.(?:new|create|get|build)\w*Intent\b)")),
]
# a screen whose kind says it is a dialog or a sheet is shown as a modal, but its name alone
# is no call: `val s = InfoBottomSheet.newInstance(); list.add(s)` shows nothing
_MODAL_NAMES = re.compile(r"DialogFragment|BottomSheet|AlertDialog")
_CALL = re.compile("|".join(f"(?:{rx.pattern})" for how, rx in _HOW if how != "tab"))

_TRIGGER: list[tuple[str, re.Pattern[str]]] = [
    ("link", re.compile(
        r"[Dd]eep_?[Ll]ink|handleIntent|onNewIntent|onOpenURL|openURL|universalLink|userActivity|"
        r"Linking\.|getInitialLink|uriLinkStream|PendingIntent|onMessageReceived|"
        r"NotificationCompat|UNUserNotificationCenter|didReceive\s+response|"
        r"notificationResponse|onNotification\w*")),
    ("menu", re.compile(
        r"onOptionsItemSelected|onMenuItemClick|onContextItemSelected|MenuItem|menuItem|"
        r"DropdownMenuItem|PopupMenu|\bmenu\b|R\.id\.menu_|UIMenu|UIAction|toolbarItem|"
        r"ToolbarItem|barButtonItem|UIBarButtonItem|actions:\s*\[|[Oo]verflow_?[Mm]enu|"
        r"showOverflow")),
    ("tap", re.compile(
        r"[oO]n\w*Click\w*|\w+Tapped\b|didTap\w*|\w+Clicked\b|clickable|onTap|onPressed|"
        r"onPress\b|onPress:|"
        r"onLongPress|onLongClick|\bButton\b|IconButton|TextButton|ElevatedButton|ListTile|"
        r"InkWell|GestureDetector|Touchable|Pressable|NavigationLink|@IBAction|addTarget|"
        r"didSelectRowAt|didSelectItemAt|onItemClick|onItemSelected|onSelect\w*|"
        r"\.onTapGesture|tapGesture|Link\(|onSubmit|onSearch|on[A-Z]\w*\s*=\s*\{|"
        r"on[A-Z]\w*:\s*\(")),
    ("automatic", re.compile(
        r"onCreate\b|onCreateView|onViewCreated|onResume|onStart\b|viewDidLoad|"
        r"viewWillAppear|viewDidAppear|LaunchedEffect|useEffect|componentDidMount|initState|"
        r"didChangeDependencies|\.onAppear|\.task\s*\{|addPostFrameCallback|"
        r"SideEffect|DisposableEffect|onboarding|[Ss]plash")),
]
_FUNCTION = re.compile(
    r"^\s*(?:(?:public|private|internal|protected|override|open|static|final|async|"
    r"suspend|@\w+)\s+)*(?:fun|func|def|function|void|Widget|Future)\b|=>\s*\{?\s*$|"
    r"\bclass\s+\w+")


def label(paths: list[SourcePath], root: Path) -> None:
    """Set certainty, how and trigger on every path (in place), from its sites' code."""
    files: dict[str, list[str]] = {}
    names = {n for p in paths for n in (p.src, p.dst) if n}
    screen = (re.compile(r"\b(" + "|".join(sorted(map(re.escape, names), key=len, reverse=True))
                         + r")\b") if names else None)
    for path in paths:
        best: tuple[Certainty, str, str] | None = None
        for site in path.sites:
            found = _site(site, root, files, path.dst, screen)
            if found and (best is None or (found[0] is Certainty.CALL
                                           and best[0] is not Certainty.CALL)):
                best = found
            if best and best[0] is Certainty.CALL:
                break
        if best:
            path.certainty, path.how, path.trigger = best


def _site(site: str, root: Path, files: dict[str, list[str]], dst: str = "",
          screen: re.Pattern[str] | None = None) -> tuple[Certainty, str, str] | None:
    if site == HOST_SITE:
        return Certainty.REFERENCE, "start", ""
    name, _, number = site.rpartition(":")
    if not name or not number.isdigit():
        return None
    if name not in files:
        try:
            text = (root / name).read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""
        files[name] = lines_of(strip_comments(text))
    lines = files[name]
    at = int(number) - 1
    if not 0 <= at < len(lines):
        return None
    ahead = [lines[at]]
    for line in lines[at + 1:at + AFTER + 1]:
        if _FUNCTION.search(line) or (screen is not None and any(
                m.group(1) != dst for m in screen.finditer(line))):
            break                       # another function, or the call of another screen
        ahead.append(line)
    shown = _followed(lines, at)
    if shown is not None:
        ahead = [shown]
    certainty = (Certainty.CALL if any(_CALL.search(line) for line in ahead)
                 else Certainty.REFERENCE)
    return certainty, _how(ahead), _trigger(lines, at)


_HELD = re.compile(r"(?:\b(?:let|var|val|final|const)\s+|\bself\.|^\s*)(\w+)\s*(?::[^=]+)?=(?!=)")


def _followed(lines: list[str], at: int) -> str | None:
    """When the site keeps its screen in a variable, the later line that shows it (a
    navigation call naming the variable), else None."""
    held = _HELD.search(lines[at])
    if not held or held.group(1) in {"if", "return", "case"}:
        return None
    name = re.compile(rf"\b{re.escape(held.group(1))}\b")
    for line in lines[at + 1:at + FOLLOW + 1]:
        if _FUNCTION.search(line):
            return None
        if name.search(line) and _CALL.search(line):
            return line
    return None


def _how(ahead: list[str]) -> str:
    """The kind of the nearest call that shows the screen: the site's own line first."""
    for line in ahead:
        for how, rx in _HOW:
            if rx.search(line) or (how == "modal" and _MODAL_NAMES.search(line)):
                return how
    return ""


def _trigger(lines: list[str], at: int) -> str:
    """What sets the site off: the nearest sign at or above it, up to its function."""
    for i in range(at, max(-1, at - BEFORE - 1), -1):
        for trigger, rx in _TRIGGER:
            if rx.search(lines[i]):
                return trigger
        if i < at and _FUNCTION.search(lines[i]):
            break
    return ""
