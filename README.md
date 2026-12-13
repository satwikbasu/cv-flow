# cv-flow

Find real jobs in India, without scams or dead posts, and get a résumé tailored for each one.
cv-flow runs on your computer. You pick the jobs and you apply yourself.

![The cv-flow Jobs page](docs/site/assets/shots/jobs-light.png)

## Download

- Windows: [cv-flow-Setup-x64.exe](https://github.com/satwikbasu/cv-flow/releases/latest/download/cv-flow-Setup-x64.exe)
- Linux: [cv-flow-x86_64.AppImage](https://github.com/satwikbasu/cv-flow/releases/latest/download/cv-flow-x86_64.AppImage)

The Windows installer is not signed yet, so Windows shows "Windows protected your PC". The
[Windows guide](https://satwikbasu.github.io/cv-flow/install-windows.html) shows how to check the file
and continue. Guides, pricing and answers are on the [website](https://satwikbasu.github.io/cv-flow/).

## Start in 60 seconds

1. Install and open cv-flow.
2. Drop your résumé (PDF, Word or text) and answer five quick questions. No résumé? Write a few lines.
3. Connect a free AI service. Groq is the easiest: [get a key](https://satwikbasu.github.io/cv-flow/ai-key.html).
4. Press **Find jobs**. Press **Tailor résumé** on the ones you like. It rewords what you wrote and blocks new numbers, tools and seniority claims, so read the result before you open the post and apply.

## What it filters

It searches the career pages of more than 150 companies and open remote job boards (LinkedIn, Indeed
and Naukri are optional and off by default). It drops posts that ask for a fee, "earn daily" offers,
jobs far too senior for you and jobs outside India. It keeps and marks posts that look old or reposted,
service bonds, no stated pay, WhatsApp-only contact and staffing firms. The dropped ones are listed
with the reason so you can check.

## Free and Pro

Free: 5 jobs per search, 2 searches and 5 tailored résumés a day, all the checks, your own AI key.
Pro (coming soon, not on sale yet): no daily caps from us, an application board, a company watchlist and more;
your own AI key limits still apply. See [pricing](https://satwikbasu.github.io/cv-flow/pricing.html).

## Run it on your own server

```bash
curl -fsSL https://raw.githubusercontent.com/satwikbasu/cv-flow/main/scripts/bootstrap.sh | bash -s -- --web
```

The web app sits behind a password and listens on `127.0.0.1:8420`. Reach it through an SSH tunnel or
Tailscale and do not expose the port. Details: [server guide](https://satwikbasu.github.io/cv-flow/server.html).

There is also a Telegram bot for people who prefer a chat: [docs/telegram-bot.md](docs/telegram-bot.md).

## Before you use it

- **Job sites.** LinkedIn, Indeed and Naukri do not allow automated searches in their terms and may
  block you for a while. cv-flow leaves them off until you switch them on; searches then run from your
  own connection. Company pages and open boards are read through their public feeds.
- **What the AI service sees.** Your résumé text and the text of job posts go to the AI service you
  choose. Read its data policy. Free plans have daily limits that change without notice. With
  Ollama your résumé stays on your computer, but job sites still get your search words. "Start over" in Settings keeps your AI key, licence, search settings and logs; delete the data folder (`%LOCALAPPDATA%\cv-flow` on Windows, `~/.local/share/cv-flow` on Linux) to remove everything. See [privacy](https://satwikbasu.github.io/cv-flow/privacy.html).
- **Scanned PDFs** have no text to read. Export a text-based PDF or use a Word file.
- **Made for India.** Pay is in lakhs a year and the scam checks are written for Indian posts.
- **It never applies for you.** Read every tailored résumé before you send it.

## Development

```bash
pip install -e ".[dev,app]"
pytest && ruff check . && mypy
cd web && npm ci && npm test && npm run build       # only when you change the pages
```

See [CONTRIBUTING.md](CONTRIBUTING.md), [docs/building.md](docs/building.md) for packaging and
releases, and [docs/roadmap.md](docs/roadmap.md) for where this is going.

## Licence

Copyright (C) 2026 satwikbasu. GNU Affero General Public License v3.0 or later; see [LICENSE](LICENSE).
Security reports go through [SECURITY.md](SECURITY.md).
