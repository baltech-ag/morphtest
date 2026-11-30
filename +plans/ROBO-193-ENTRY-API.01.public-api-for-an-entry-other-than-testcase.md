# Public API for an entry other than TestCase

## Context

Follow-up to ROBO-193. RoboTest depends on morphtest but uses its own meta root, its own
concrete entry `TestRun` and its own runner, not morphtest's `TestCase`/`TestSuite`, the
pytest plugin or `morphtest run`. It works around several private or `TestCase`-only parts
of morphtest (RoboTest branch ROBO-193: `robotest/runner.py`, `tasks/run.py`,
`tasks/jobs.py`, `tasks/dev.py`). The API shall be settled before the first PyPI release.

Not in scope: lifecycle/runner/persistent state, other entries for the pytest plugin or
`morphtest run`, changes to the meta root concept, the changes in RoboTest.

## Decisions

- The entry is the class variable `entry` of a `BaseTestSuite` subclass and no condition.
  The constructor form `BaseTestSuite(Entry, ...)` is dropped, as one class with both forms
  would be ambiguous and an additional `EntryTestSuite` is not needed. The entry can still
  be passed as a condition, in any position.
- `recommended_components` and `group_by` default to the class variables of the entry
  implementation (empty if not defined); arguments of the same name replace them.
- The lookup by name consists of class methods of the suite, not of `Component`: RoboTest
  does not inherit from `morphtest.Component`, the search covers everything reachable from
  the entry (not only what is below a component), and the suite fixes the entry. No `entry`
  parameter whose `TestCase` default could be used by mistake.
- `parse_condition` raises `InvalidConditionError` (also for unknown components), so callers
  catch a single exception and need neither typer nor `CliError`.
- `describe()` returns the text instead of printing it and raises `NoSolutionError`.
- `make_source_url(template, root=...)`: components outside of an explicit `root` get no
  link. Without `root`, the behavior of the CLI is kept (relative to the working directory,
  absolute outside of it).
- `python-sat>=1.8.dev30`: the first release with wheels for Python 3.11 to 3.14 on Linux,
  Windows and macOS. The limit is packaging, the solver also works with older releases.

## Changes

1. `morphtest/suite.py`: `BaseTestSuite` with `entry`, `describe()` and the class methods
   `components_by_name()`, `find_component()`, `parse_condition()`,
   `condition_completions()`; `TestSuite` uses the same mechanism; `InvalidConditionError`.
2. `morphtest/overview.py`: `make_source_url` (from the private `cli._source_url`).
3. `morphtest/cli.py`, `morphtest/pytest_plugin.py`: only call the library.
4. `morphtest/__init__.py`: export `InvalidConditionError`, `UnknownComponentError`.
5. `pyproject.toml`, `uv.lock`: minimum `python-sat` version.
6. `tests/test_entry.py` (entry on a separate meta root), `tests/test_suite.py`, README,
   AGENTS.md.

## Public breaks

- `BaseTestSuite(Entry, ...)` needs a subclass with `entry`; its settings no longer default
  to empty. The instance attribute `entry_component` is now `entry`.
- `morphtest.suite.find_component`/`components_by_name` are class methods,
  `morphtest.cli.parse_condition` is `TestSuite.parse_condition` (`InvalidConditionError`
  instead of `CliError`).
- Behavior of `TestCase`/`TestSuite`, CLI output, exit codes and pytest plugin stays.

## Follow-up in RoboTest (after moving its pin)

| RoboTest | Replacement |
|---|---|
| `TestSuite.__init__`, `_recommended_components`, `_group_by` | `class TestSuite(BaseTestSuite[TestRun]): entry = TestRun` |
| `_resolve_component(name)` | `TestSuite.parse_condition(name)` |
| `get_completions()` | `{"-c": TestSuite.condition_completions()}` |
| `morphtest.cli.describe(path)` with `typer.Exit` | `print(ts.describe())` with `NoSolutionError` |
| `_github_url` | `make_source_url("https://github.com/baltech-ag/RoboTest/blob/master/{path}#L{line}", root=ProjectRootPath)` |
| `python-sat>=1.9.dev17` | none |

## Verification

- `uv run inv all`; unit tests on Python 3.11 to 3.14 (Windows).
- `python-sat`: unit tests and a throwaway stress test (incremental solving with
  assumptions against brute force, all four backends) with the releases 1.8.dev14 to
  1.9.dev25 on Python 3.11 to 3.14, where Windows wheels exist.
- A consumer resolves the pre-release with uv and pip in their default settings. uv with
  `prerelease = "explicit"` needs `python-sat` in the project itself, `"disallow"` cannot
  resolve it.
- Not verified: solver runs on Linux and macOS (only the wheel listing), the replacements
  inside RoboTest.
