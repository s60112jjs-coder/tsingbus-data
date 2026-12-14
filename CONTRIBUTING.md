# Contributing | 貢獻指南

Verified timetable corrections, reproducible bugs, regression tests and documentation improvements are welcome. Published transport data must remain accurate and compatible.

## Report an issue

Use [GitHub Issues](https://github.com/s60112jjs-coder/tsingbus-data/issues). Include the affected dataset, route, direction, stop, service date/time (Taiwan time), expected and observed behavior, and official source URL. Include a redacted screenshot or minimal reproduction if useful. Never post credentials or personal passenger information.

## Development

1. Fork or create a topic branch from main.
2. Use Python 3.12 in an isolated virtual environment.
3. From the repository root, install dependencies and run tests:

```sh
python -m pip install requests beautifulsoup4
python -m unittest discover -s tests -v
```

Focused checks used by current workflows:

```sh
python -m unittest discover -s tests -p 'test_campus_autoupdate.py' -v
python -m unittest discover -s tests -p 'test_*transit*.py' -v
```

Prefer offline fixtures. Do not use production TDX credentials, dispatch publication workflows, or run live updates against production for a routine contribution. Inspect script options and use a disposable checkout for experiments.

## Data integrity

- Keep route, stop and direction identifiers stable and preserve schema compatibility.
- Do not invent missing times or treat origin-only times as stop-level times.
- Preserve reviewed exceptions and distinguish confirmed service changes from unconfirmed hints.
- Do not weaken validation merely to make a failing sync succeed.
- Include official source evidence and regression tests for changes to parsing or data rules.
- Do not manually change generated data or the manifest without understanding the publication contract.

## Pull requests

Describe the change, evidence, compatibility impact and tests actually run. Use a focused diff. Leave deployment and production data updates to the maintainer. Contributions must be your own or appropriately licensed; by submitting project-owned software changes you agree to license them under the project's MIT terms. Identify third-party materials and their applicable terms separately.

安全漏洞請參閱 [SECURITY.md](SECURITY.md)。交通資料有誤時，請提供官方來源、路線方向及實際日期，不要在公開 Issue 留下個人資料或金鑰。
