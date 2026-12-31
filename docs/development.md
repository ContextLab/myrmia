# Development and release checks

Use Python 3.12 in a fresh virtual environment. Run these commands from the repository root. The core supports Python 3.10 and the docs require 3.11 or newer.

```sh
python -m pip install -e '.[docs,browser,release]'
python -m playwright install chromium
python -m unittest discover -v
python -m tests.browser
python -m sphinx -W --keep-going -b html docs docs/_build/html
python -m tests.docs_browser docs/_build/html
python -m build
python -m twine check --strict dist/*
```

The tests run each tutorial and compare its output with the guide. Chromium tests use temporary data and simulated replies to check the board, downloads and mobile layout. Keep paid and private server tests outside CI.

## Isolating the mock servers

If an earlier test stopped during a mock request, Myrmia may report that the previous inference could still be active. On macOS or Linux, run the offline suite with a temporary home directory so it gets a clean set of mock server locks. Keep the normal browser executable path if you use the optional browser tests. Leave the existing locks intact. Use your usual home directory for real inference so controllers can see each other's reservations.

```sh
HOME="$(mktemp -d)" python -m unittest discover -q
```

## Release checklist

1. Check the version in `myrmia/__init__.py`, licenses, project links, README and public API. Review the file list in both archives. Build from a clean checkout to exclude stale files.
2. Install the wheel in a clean environment outside the checkout. Run the demo, tutorials, board and API tests. Extract the source distribution in a second directory, install and repeat. Require a clean strict documentation build and independent review of the package, web UI and docs.
3. Verify the [latest Read the Docs build](https://app.readthedocs.org/projects/myrmia/builds/). The [build configuration](https://github.com/ContextLab/myrmia/blob/main/.readthedocs.yaml) runs tutorials and treats Sphinx warnings as errors.
4. Review the archives with the maintainers before publication. Follow the [Python Packaging User Guide](https://packaging.python.org/en/latest/tutorials/packaging-projects/) for a TestPyPI rehearsal. The test workflow never uploads a release.

See [Contributing](https://github.com/ContextLab/myrmia/blob/main/CONTRIBUTING.md) for the source map and review process.
