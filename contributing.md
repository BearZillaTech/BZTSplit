# Contributing to BZTSplit

Thanks for your interest in BZTSplit! Bug reports, ideas and pull requests are welcome.

## Reporting a problem

Open an issue on GitHub and include:

- the command you ran (the exact options and file names, without private content)
- what you expected to happen and what happened instead, including any error message
- your operating system and the output of `python --version`

## Setting up

BZTSplit needs Python 3.10 or newer and has no dependencies besides the standard library.

```
git clone https://github.com/BearZillaTech/BZTSplit.git
cd BZTSplit
python -m pip install -e ".[dev]"
```

This installs the `bztsplit` command in editable mode, plus `pytest` and `ruff`.

## Before you open a pull request

Run the tests and the linter. GitHub Actions runs the same two commands on Linux, macOS and
Windows, so a pull request needs both to pass:

```
pytest
ruff check .
```

Please also:

- **Add or update tests** for any change in behavior. The tests are in `tests/`.
- **Keep part files HJSplit compatible**: parts are named `name.ext.001`, `name.ext.002`, and so on.
- **Keep it dependency free.** BZTSplit should keep running with only the Python standard library.
- **Never leave damaged output behind.** Failed or interrupted work should clean up after itself.
- **Update `CHANGELOG.md`** under an "Unreleased" heading, and the README if options change.
- **Keep copyright notices.** BZTSplit is based on OpenHJSplit by marcomg. Leave existing
  copyright headers in place, and add your own line below them for substantial changes.

## How the code is organized

- `bztsplit.py` is the command-line interface: options, progress bar, exit codes.
- `libbztsplit.py` does the work: splitting, joining, and the disk space and Windows long
  path checks. It raises `BZTSplitError` for expected problems instead of exiting, so it can
  be used from other Python code and tested easily.
- `libitunitsconversion.py` converts sizes such as `5MiB` to bytes and back.

## Releasing (for maintainers)

1. Update the version in `pyproject.toml` and `bztsplit.py`, and add the release to `CHANGELOG.md`.
2. Make sure CI is green on the default branch.
3. Create a GitHub release with a matching tag. Publishing the release triggers the
   "Publish to PyPI" workflow.

## License

By contributing, you agree that your contributions are licensed under the GPLv3, the same as
the rest of the project.
