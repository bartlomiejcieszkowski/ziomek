"""A folder of python modules under the package must be a package itself.

The build ships Python files only, and reads a folder as a package when it holds an
`__init__.py`. A folder without one is skipped silently: the checkout imports it as an
implicit namespace package, tests pass, and the installed distribution is missing the
code. This happened to the benchmark module, whose two modules import fine from a
checkout and raise `ModuleNotFoundError` once installed with pip.
"""

import sys
from pathlib import Path

import pytest

PACKAGE_ROOT = Path(__file__).resolve().parent.parent / "src" / "ziomek"

# Data folders, read by path at run time and carried into the distribution by a
# force-include. They hold no modules, so they are not meant to be packages.
DATA_FOLDERS = {"resources"}


def _folder_tree(root: Path) -> "dict[Path, list[Path]]":
    """Every folder under root, with the python modules it holds directly."""
    found: dict[Path, list[Path]] = {}
    for path in sorted(root.rglob("*")):
        if not path.is_dir() or "__pycache__" in path.parts:
            continue
        found[path] = sorted(p for p in path.glob("*.py"))
    return found


def test_the_installed_package_folder_is_there_to_be_read_at_all() -> None:
    assert PACKAGE_ROOT.is_dir(), f"no package folder at {PACKAGE_ROOT}"


@pytest.mark.parametrize(
    "folder,modules",
    sorted(
        (path, modules)
        for path, modules in _folder_tree(PACKAGE_ROOT).items()
        if all(part not in DATA_FOLDERS for part in path.relative_to(PACKAGE_ROOT).parts)
    ),
    ids=lambda value: value.name if isinstance(value, Path) else "modules",
)
def test_every_folder_holding_modules_is_a_package(folder: Path, modules: list[Path]) -> None:
    """A folder with modules in it needs an `__init__.py` to be shipped at all."""
    if not modules:
        return  # nothing to ship, so nothing can be lost
    assert (folder / "__init__.py").is_file(), (
        f"{folder.relative_to(PACKAGE_ROOT.parent)} holds {len(modules)} module(s) "
        f"({', '.join(m.name for m in modules)}) and no __init__.py, so the built "
        "distribution leaves them out while a checkout imports them anyway"
    )


def test_the_distribution_imports_by_the_word_the_code_uses() -> None:
    """What the command tree imports is what has to survive the build."""
    from ziomek.benchmark import speed, store  # noqa: F401

    assert store.create_run is not None
    assert speed.main is not None


def test_the_namespace_import_the_checkout_lets_slip_is_the_tell() -> None:
    """A folder without `__init__.py` imports as a namespace package, which is how the
    omission stays hidden here and shows up only after install."""
    import importlib.util

    for name in ("ziomek.benchmark", "ziomek.benchmark.store"):
        importlib.invalidate_caches()
        spec = importlib.util.find_spec(name)
        assert spec is not None, f"{name} does not import at all"
    benchmark = sys.modules.get("ziomek.benchmark") or importlib.import_module("ziomek.benchmark")
    assert getattr(benchmark, "__file__", None), (
        "ziomek.benchmark answered no __file__, which is what an implicit namespace "
        "package looks like — a real package would answer its own __init__.py"
    )
