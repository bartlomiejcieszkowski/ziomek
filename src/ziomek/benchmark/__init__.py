"""Measurements which cost something: what a voice took to speak, and where a run is kept.

`store` writes and reads a run on disk, `speed` measures speaking through the app's own
speech path. Both are reached from the `benchmark` command tree.

This folder needs its own `__init__.py` to be shipped at all: the build carries Python
files only, and reads a folder as a package when one is present, without which the
checkout imports these modules as an implicit namespace package and the installed
distribution answers nothing for them.
"""
