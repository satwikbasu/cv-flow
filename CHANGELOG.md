# Changelog

All notable changes to cv-flow are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [0.2.0] - Unreleased

cv-flow is now an app first. You install it, answer a few questions and find jobs,
without a terminal and without Telegram.

### Added

- A desktop app for Windows and Linux, and a web app you can run on your own server
  behind a password.
- A setup on one page: drop your resume, see what was found, answer five quick questions,
  connect a free AI service and watch the first search.
- A live view of each search. Every post moves through the checks as it is read, and the ones
  that fall out stay in a tray with the reason.
- Resume pages with a slider from the old wording to the new.
- Going through jobs one by one, with swipes or arrow keys, and a command box (Ctrl+K).
- Company career sites and open job boards as job sources, next to the existing boards.
- Checks for scam posts and for stale or reposted jobs. Clear scams are taken out, the rest are
  marked.
- Free limits shown in the app: how many searches and tailored resumes are left today.
- A Windows installer (no administrator rights needed), a Linux AppImage, and a server
  install option for the web app.

### Changed

- The Telegram bot is still available, but it is now one way to use cv-flow, not the only one.

## [0.1.1] - 2026-12-08

### Fixed

- `/onboard` answers on a fresh install, and the bot goes live without a restart.
- The bot stops calling the AI service once its limit is used up or the key is rejected.
- Resume tailoring is sturdier and says so when nothing changed.
- Discovery logs each stage, `/discover` shows progress, and the heartbeat is off by default.
- A clear message when Telegram rejects the bot token.

## [0.1.0] - 2026-11-16

First public release: a self-hosted Telegram bot that finds well-matched jobs every day
and tailors your LaTeX resume for each posting.

### Added

- Daily job search across several boards, with duplicate removal and ranking against your profile.
- Resume tailoring that compiles a PDF with Tectonic and lists what changed.
- Onboarding from your existing resume.
- One-command installer for Ubuntu and Debian.

[0.2.0]: https://github.com/satwikbasu/cv-flow/compare/v0.1.1...HEAD
[0.1.1]: https://github.com/satwikbasu/cv-flow/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/satwikbasu/cv-flow/releases/tag/v0.1.0
