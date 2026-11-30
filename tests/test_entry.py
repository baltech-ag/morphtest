"""
suites, lookup and description with an entry other than morphtest's TestCase

The components are defined on module level, as components are looked up by their
__qualname__. They have their own meta root, so they do not mix with other tests.
"""

import abc
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import ClassVar

import pytest

from morphtest import (
    AllOf,
    BaseTestSuite,
    Component,
    ComponentMeta,
    Dependency,
    InvalidConditionError,
    NoSolutionError,
    OneOf,
    TestCase,
    TestSuite,
    UnknownComponentError,
)
from morphtest.overview import make_source_url


class OtherRoot(metaclass=ComponentMeta):
    def __init__(self, **kwargs: object) -> None:
        pass


class Device(OtherRoot, abc.ABC): ...


class Device_Big(Device): ...


class Device_Small(Device): ...


class Job(OtherRoot, abc.ABC): ...


class Job_A(Job): ...


class Job_B(Job):
    device: Dependency[Device_Small]


class Run(OtherRoot):
    """concrete entry with settings, like RoboTest's TestRun"""

    recommended_components: ClassVar[Sequence[ComponentMeta]] = (Device_Small, Job_B)
    group_by: ClassVar[Sequence[ComponentMeta]] = (Device,)

    job: Dependency[Job]
    device: Dependency[Device]


class PlainRun(OtherRoot):
    """entry without settings"""

    job: Dependency[Job]
    device: Dependency[Device]


class RunSuite(BaseTestSuite[Run]):
    entry = Run


class PlainRunSuite(BaseTestSuite[PlainRun]):
    entry = PlainRun


class TestEntry:
    def test_entry_is_no_condition(self) -> None:
        ((conditions, _),) = RunSuite(Device).conditions()
        assert conditions == {Device.all_of}

    def test_settings_come_from_entry_implementation(self) -> None:
        # Job_B is recommended, but only possible on Device_Small
        assert list(map(str, RunSuite(Device))) == [
            "Run[Device=Device_Big, Job=Job_A]",
            "Run[Device=Device_Small, Job=Job_B]",
        ]
        # sorted by Device, then Job (group_by)
        assert list(map(str, RunSuite(Job, Device))) == [
            "Run[Device=Device_Big, Job=Job_A]",
            "Run[Device=Device_Small, Job=Job_A]",
            "Run[Device=Device_Small, Job=Job_B]",
        ]
        assert list(map(str, RunSuite())) == ["Run[Device=Device_Small, Job=Job_B]"]

    def test_group_by_of_entry_changes_order(self) -> None:
        # fmt: off
        class Base(metaclass=ComponentMeta): pass
        class A(Base, abc.ABC): pass
        class A_0(A): pass
        class A_1(A): pass
        class B(Base, abc.ABC): pass
        class B_0(B): pass
        class B_1(B): pass
        class Entry(Base):
            group_by = (B, A)
            a: Dependency[A]
            b: Dependency[B]
        class Suite(BaseTestSuite[Entry]):
            entry = Entry
        # fmt: on

        assert list(map(str, Suite(A, B))) == [
            f"{Entry}[{A}={A_0}, {B}={B_0}]",
            f"{Entry}[{A}={A_1}, {B}={B_0}]",
            f"{Entry}[{A}={A_0}, {B}={B_1}]",
            f"{Entry}[{A}={A_1}, {B}={B_1}]",
        ]
        assert list(map(str, Suite(A, B, group_by=(A, B)))) == [
            f"{Entry}[{A}={A_0}, {B}={B_0}]",
            f"{Entry}[{A}={A_0}, {B}={B_1}]",
            f"{Entry}[{A}={A_1}, {B}={B_0}]",
            f"{Entry}[{A}={A_1}, {B}={B_1}]",
        ]

    def test_entry_without_settings(self) -> None:
        (depset,) = PlainRunSuite(Device_Small)
        assert str(depset) == "PlainRun[Device=Device_Small, Job=Job_A]"
        assert depset.recommended_components == []
        assert list(map(str, PlainRunSuite())) == [
            "PlainRun[Device=Device_Big, Job=Job_A]"
        ]

    def test_settings_can_be_passed(self) -> None:
        (depset,) = RunSuite(recommended_components=[Device_Big], group_by=[])
        assert str(depset) == "Run[Device=Device_Big, Job=Job_A]"

    def test_nested_conditions_and_repeat(self) -> None:
        ts = RunSuite(Device_Small)
        with ts(Job_A):
            ts(repeat=2)
        ts(Job_B)
        assert list(map(str, ts)) == [
            "Run[Device=Device_Small, Job=Job_A]",
            "Run[Device=Device_Small, Job=Job_A]",
            "Run[Device=Device_Small, Job=Job_B]",
        ]

    def test_builds_entry(self) -> None:
        (depset,) = RunSuite()
        run = depset.build()
        assert type(run) is Run
        assert type(run.device) is Device_Small

    def test_entry_may_be_a_condition(self) -> None:
        # in any position
        for ts in (RunSuite(Run, Device_Big), RunSuite(Device_Big, Run)):
            assert list(map(str, ts)) == ["Run[Device=Device_Big, Job=Job_A]"]

    def test_missing_entry(self) -> None:
        class SuiteWithoutEntry(BaseTestSuite[Run]):
            pass

        with pytest.raises(TypeError, match="SuiteWithoutEntry does not define"):
            SuiteWithoutEntry(Device)
        with pytest.raises(TypeError, match="SuiteWithoutEntry does not define"):
            SuiteWithoutEntry.find_component("Device")

    def test_test_suite_uses_the_same_mechanism(self) -> None:
        assert issubclass(TestSuite, BaseTestSuite)
        assert TestSuite.entry is TestCase


class TestLookup:
    def test_components_by_name(self) -> None:
        assert set(RunSuite.components_by_name()) == {
            *("Run", "Job", "Job_A", "Job_B", "Device", "Device_Big", "Device_Small")
        }
        assert "Run" not in TestSuite.components_by_name()

    def test_find_component(self) -> None:
        assert RunSuite.find_component("Device_Big") is Device_Big
        with pytest.raises(UnknownComponentError, match="did you mean: Device_Big"):
            RunSuite.find_component("Device_Bigg")
        with pytest.raises(UnknownComponentError, match="unknown component TestCase"):
            RunSuite.find_component("TestCase")

    def test_entry_of_test_suite_is_test_case(self) -> None:
        assert TestSuite.find_component("TestCase") is TestCase
        assert TestSuite.parse_condition("TestCase.one_of") == TestCase.one_of
        assert "TestCase.one_of" in TestSuite.condition_completions("TestCase.")

    def test_parse_condition(self) -> None:
        assert RunSuite.parse_condition("Device") is Device
        assert RunSuite.parse_condition("Device.all_of") == AllOf(Device)
        assert RunSuite.parse_condition("Device.one_of") == OneOf(Device)

    @pytest.mark.parametrize(
        ("text", "message"),
        [
            ("Device.any_of", "unknown suffix .any_of in Device.any_of"),
            ("Device.all_of.one_of", "unknown suffix .all_of.one_of"),
            ("Devic", "unknown component Devic .did you mean: Device"),
            ("TestCase", "unknown component TestCase"),
        ],
    )
    def test_parse_invalid_condition(self, text: str, message: str) -> None:
        with pytest.raises(InvalidConditionError, match=message):
            RunSuite.parse_condition(text)

    def test_condition_completions(self) -> None:
        assert RunSuite.condition_completions("Device_B") == [
            "Device_Big",
            "Device_Big.all_of",
            "Device_Big.one_of",
        ]
        completions = RunSuite.condition_completions()
        assert len(completions) == 3 * len(RunSuite.components_by_name())
        for completion in completions:
            RunSuite.parse_condition(completion)


class TestDescribe:
    def test_shows_conditions_tests_and_components(self) -> None:
        ts = RunSuite(Device)
        ts(Job_A.one_of, repeat=2)

        assert ts.describe().splitlines() == [
            "# CONDITIONS",
            "Device.all_of, Job_A.one_of (repeat=2)",
            "",
            "# TESTS",
            "Run[Device=Device_Big, Job=Job_A]",
            "Run[Device=Device_Big, Job=Job_A]",
            "Run[Device=Device_Small, Job=Job_A]",
            "Run[Device=Device_Small, Job=Job_A]",
            "",
            "# COMPONENTS",
            "Device: 4",
            "Device_Big: 2",
            "Device_Small: 2",
            "Job: 4",
            "Job_A: 4",
            "Run: 4",
            "------",
            "4 tests in this test suite",
        ]

    def test_suite_without_conditions(self) -> None:
        assert "1 tests in this test suite" in PlainRunSuite().describe()

    def test_raises_no_solution_error(self) -> None:
        with pytest.raises(NoSolutionError):
            RunSuite(Job_B, Device_Big).describe()


class TestMakeSourceUrl:
    TEMPLATE = "https://example.com/{path}#L{line}"

    def test_path_relative_to_root(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.chdir(tmp_path)  # the working directory is irrelevant
        root = Path(__file__).parent.parent

        for source_url in (
            make_source_url(self.TEMPLATE, root=root),
            make_source_url(self.TEMPLATE, root=str(root)),
        ):
            url = source_url(Device_Big)
            assert url is not None
            path, _, line = url.partition("#L")
            assert path == "https://example.com/tests/test_entry.py"
            source = Path(__file__).read_text(encoding="utf-8").splitlines()
            assert source[int(line) - 1].startswith("class Device_Big")

    def test_no_link_outside_of_root(self, tmp_path: Path) -> None:
        assert make_source_url(self.TEMPLATE, root=tmp_path)(Device) is None

    def test_default_root_is_working_directory(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        source_url = make_source_url(self.TEMPLATE)

        monkeypatch.chdir(Path(__file__).parent)
        url = source_url(Device)
        assert url is not None
        assert url.startswith("https://example.com/test_entry.py#L")

        monkeypatch.chdir(tmp_path)
        url = source_url(Device)
        assert url is not None
        assert url.startswith(
            f"https://example.com/{Path(__file__).resolve().as_posix()}#L"
        )

    def test_local_links_without_template(self) -> None:
        url = make_source_url()(Component)
        assert url is not None
        assert url.startswith("file:///")
        assert "component.py#L" in url

    def test_no_link_without_source(self) -> None:
        # e.g. defined in an interactive session
        component = ComponentMeta("NoSource", (), {"__module__": "builtins"})
        assert make_source_url()(component) is None


def test_library_does_not_import_typer() -> None:
    code = "import sys, morphtest, morphtest.overview; sys.exit('typer' in sys.modules)"
    subprocess.run([sys.executable, "-c", code], check=True)  # noqa: S603 fixed command
