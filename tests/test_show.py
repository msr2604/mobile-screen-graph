"""The graph written out for a person: the lists, the Mermaid picture, coverage."""

from mobile_screen_graph import Certainty, Scope, SourceMap, SourcePath, SourceScreen, cover, show


def graph(extra: int = 0) -> SourceMap:
    screens = [SourceScreen("HomeActivity", "activity", "app/Home.kt", 3),
               SourceScreen("LoginActivity", "activity", "app/Login.kt", 9, Scope.SIGN_IN),
               SourceScreen("ArticleFragment", "fragment", "app/ui/Article.kt", 12)]
    screens += [SourceScreen(f"Extra{i}", "compose", "app/Nav.kt", i) for i in range(extra)]
    paths = [SourcePath("HomeActivity", "LoginActivity", scope=Scope.SIGN_IN,
                        certainty=Certainty.CALL, how="push"),
             SourcePath("HomeActivity", "ArticleFragment", certainty=Certainty.CALL, how="push"),
             SourcePath("ArticleFragment", "HomeActivity")]
    paths += [SourcePath("HomeActivity", f"Extra{i}", certainty=Certainty.CALL)
              for i in range(extra)]
    return SourceMap("demo", "android", ".", "", "HomeActivity", screens, paths)


def test_the_listing_names_every_screen_and_path_in_columns() -> None:
    assert show.listing_text(graph()) == """\
screens (3): name, kind, file:line, scope
  HomeActivity     activity  app/Home.kt:3         in
  ArticleFragment  fragment  app/ui/Article.kt:12  in
  LoginActivity    activity  app/Login.kt:9        sign_in
paths (3): from -> to, how sure
  HomeActivity -> ArticleFragment  call
  ArticleFragment -> HomeActivity  reference
  HomeActivity -> LoginActivity    call       out: sign_in"""


def test_a_long_listing_is_cut_and_says_how_much_is_left() -> None:
    lines = show.listing_text(graph(extra=40)).splitlines()
    assert len(lines) == 2 * (1 + show.ROWS + 1)
    assert lines[show.ROWS + 1] == "  ...and 18 more (use --all)"
    assert lines[-1] == "  ...and 18 more (use --all)"
    assert "LoginActivity" not in "\n".join(lines)         # out of scope comes last
    everything = show.listing_text(graph(extra=40), None)
    assert "more" not in everything
    assert len(everything.splitlines()) == 2 + 43 + 43
    assert show.listing_text(SourceMap("demo", "ios", ".", "", "", [], [])) == (
        "screens (0): name, kind, file:line, scope\npaths (0): from -> to, how sure")


def test_the_mermaid_picture_draws_scope_start_and_certainty() -> None:
    text, left = show.to_mermaid(graph())
    assert left == ""
    assert text == """\
flowchart LR
  s0["HomeActivity"]:::start
  s1["ArticleFragment"]
  s2["LoginActivity"]:::out
  s0 -->|"push"| s1
  s1 -.-> s0
  s0 -.->|"push"| s2
  classDef out stroke-dasharray:4 4,color:#888,stroke:#888
  classDef start stroke-width:3px
  linkStyle 2 stroke:#888
"""


def test_a_name_cannot_break_out_of_its_mermaid_label() -> None:
    """Route names come from the app's code (`detail/{id}`, anything in quotes): nothing
    in one may end the label, start a new line of Mermaid, or be read as HTML."""
    odd = 'a"]; click s0 "javascript:x" %% <img src=x onerror=y> `md` #1 &amp;\nend'
    source = SourceMap("demo", "android", ".", "", odd, [
        SourceScreen(odd, "compose", "Nav.kt", 1, Scope.UNSEEN),
        SourceScreen("detail/{id}", "compose", "Nav.kt", 2)],
        [SourcePath(odd, "detail/{id}", how='x"|y')])
    text, _ = show.to_mermaid(source)
    lines = text.splitlines()
    assert lines[1] == '  s0["detail/{id}"]'
    assert lines[2] == ('  s1["a#quot;]; click s0 #quot;javascript:x#quot; #37;#37; #lt;img '
                        'src=x onerror=y#gt; #96;md#96; #35;1 #amp;amp; end"]:::out')
    assert lines[3] == "  class s1 start"
    assert lines[4] == '  s1 -.->|"x#quot;#124;y"| s0'
    assert len(lines) == 7
    assert all(line.count('"') % 2 == 0 for line in lines)


def test_a_large_picture_is_capped_and_says_so() -> None:
    big = graph(extra=300)
    text, left = show.to_mermaid(big)
    assert left == ("the picture shows 80 of 303 screens and 80 of 303 paths, those in scope "
                    "first (use --all for every one)")
    assert text.splitlines()[1] == f"  %% {left}"
    assert text.count("[") == show.MERMAID_SCREENS
    whole, left = show.to_mermaid(big, capped=False)
    assert left == ""
    assert whole.count("[") == 303
    many_paths = graph(extra=60)
    many_paths.paths += [SourcePath(f"Extra{i}", f"Extra{j}") for i in range(20)
                         for j in range(20) if i != j]
    text, left = show.to_mermaid(many_paths)
    assert "200 of 443 paths" in left
    assert text.count("-->") + text.count("-.->") == show.MERMAID_PATHS


def test_coverage_is_said_in_two_shares_and_named_lists() -> None:
    walks = [[{"screens": ["HomeActivity", "ArticleFragment"]}, {"screens": ["LoginActivity"]},
              {"screens": ["Mystery"]}]]
    assert show.coverage_text(cover(graph(), walks)) == """\
screens: 2 of 2 in scope reached (100%)
paths: 1 of 2 in scope covered (50%)
walks: 1
reached (2): ArticleFragment, HomeActivity
covered paths (1): HomeActivity -> ArticleFragment
reached but out of scope (1): LoginActivity
reached but not in the graph (1): Mystery"""
    cut = show.coverage_text(cover(graph(extra=40), []))
    assert "missed (42): " in cut
    assert cut.endswith("...and 17 more (use --all)")
    assert "more" not in show.coverage_text(cover(graph(extra=40), []), None)
