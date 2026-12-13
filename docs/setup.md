# Setting up cv-flow

Most people only need the website guides, which have pictures and every step:

- [Install on Windows](https://satwikbasu.github.io/cv-flow/install-windows.html)
- [Install on Linux](https://satwikbasu.github.io/cv-flow/install-linux.html)
- [Run it on your own server](https://satwikbasu.github.io/cv-flow/server.html)
- [Get a free AI key](https://satwikbasu.github.io/cv-flow/ai-key.html)

## The short version

1. Download the installer or AppImage from the [latest release](https://github.com/satwikbasu/cv-flow/releases/latest) and run it.
2. Answer the four setup steps: connect an AI service, add your résumé, wait while your profile is built, check your résumé.
3. Press Find jobs.

## On your own server

```bash
curl -fsSL https://raw.githubusercontent.com/satwikbasu/cv-flow/main/scripts/bootstrap.sh | bash -s -- --web
```

The app listens on `127.0.0.1:8420` only. Reach it with `ssh -L 8420:127.0.0.1:8420 you@your-server`
and browse to `http://127.0.0.1:8420`. The first password is printed once; change it with
`~/cv-flow/.venv/bin/cvflow serve --set-password`. Do not expose the port to the internet.

## From source

See [CONTRIBUTING.md](../CONTRIBUTING.md). For the Telegram bot, see [telegram-bot.md](telegram-bot.md).
