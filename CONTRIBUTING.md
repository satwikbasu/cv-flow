# Contributing

Thanks for taking a look. cv-flow is a small, single-user tool, so contributions are welcome but
the scope is deliberately narrow. This note covers how to get set up and what to expect.

## Scope

cv-flow finds jobs in India, filters out scams and stale posts, ranks what is left against your
profile and tailors your résumé to a job you pick. It is an app for Windows and Linux, a web app
you can run on your own server, and an optional Telegram bot. It does not apply to jobs, and it will
not grow a feature that does. Your data stays on your machine. Changes that keep it simple, honest
and cheap to run are the ones most likely to land.

Good first contributions: a company career board that is missing, a scam or stale-post check that
gets a real job wrong, a wording fix in the app. If you want to propose something larger, open an
issue first so we can talk it through before you spend time on it.

## Getting set up

You need Python 3.11 or newer and the Tectonic LaTeX compiler on your PATH.

```bash
git clone https://github.com/satwikbasu/cv-flow.git
cd cv-flow
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,app]"
```

Run the app from source:

```bash
cvflow app        # desktop window
cvflow serve      # web app on 127.0.0.1:8420, with a password
```

Then run the checks:

```bash
pytest            # the test suite
ruff check .      # lint
mypy              # type-check (strict, over src/)
```

The app tests build the screens and drive them without a real window. The browser test for the web
app needs Playwright's Chromium (`playwright install chromium`) and is skipped when it is missing. To click through the app by hand with fake data, run
`python -m tests.ui.demo --port 8431` (add `--ready` to skip the setup wizard).

All three should be clean before you open a pull request. The resume tests compile a real PDF, so
they need Tectonic installed; the installer in `scripts/install.sh` shows how it is pinned if you
want the same build.

## How changes are made here

The code is built test-first. Write a failing test, watch it fail, add the smallest change that
makes it pass, then commit. Keep commits small and focused, and write them in the
[Conventional Commits](https://www.conventionalcommits.org) style (`feat:`, `fix:`, `chore:`,
`docs:`). Keep the message in plain language.

Match the style of the code around you. Touch only what your change needs; please do not reformat
or refactor unrelated code in the same pull request.

## Reporting a security issue

Do not open a public issue for a security problem. Follow the steps in [SECURITY.md](SECURITY.md)
instead.

## License

cv-flow is licensed under the GNU Affero General Public License v3.0 or later. By contributing, you
agree that your contribution is licensed under the same terms. See [LICENSE](LICENSE). Packaging and releases are described in [docs/building.md](docs/building.md); the project plan is in [docs/roadmap.md](docs/roadmap.md).
