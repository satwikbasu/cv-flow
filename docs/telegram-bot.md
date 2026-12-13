# The Telegram bot

cv-flow began as a Telegram bot, and the bot still works. The desktop and web app are now the main
way to use cv-flow (see the [README](../README.md)); the bot suits people who prefer a chat and have
a server or a computer that stays on. The bot has no daily limits.

## Set up

This walks you from a fresh Ubuntu box to a running bot. It takes about ten minutes, most of it
spent getting a couple of API keys.

### What you need

- An Ubuntu 24.04 machine you control, x86_64 or arm64. A small cloud VM is plenty.
- A Telegram account.
- A Groq API key. The free plan is enough for everyday use and needs no card.

### Get your keys first

Three values, so have them ready before you run the installer.

**A Telegram bot token.** Open Telegram, message [@BotFather](https://t.me/BotFather), send
`/newbot`, and follow the prompts. It hands you a token that looks like `12345:AbCdEf...`. That is
your bot.

**Your numeric Telegram user id.** Message [@userinfobot](https://t.me/userinfobot) and it replies
with your id, a number like `87654321`. The bot will only talk to this id and ignore everyone else.

**A Groq API key.** Sign up at [console.groq.com](https://console.groq.com), open **API Keys**,
create one, and copy it. The default config uses Groq for both ranking and resume tailoring, so one
key is all you need to start.

### Run the installer

On the machine:

```bash
curl -fsSL https://raw.githubusercontent.com/satwikbasu/cv-flow/main/scripts/bootstrap.sh | bash -s -- --telegram
```

`--telegram` picks the bot (without it the installer asks which one you want). This clones the latest release into `~/cv-flow`, sets up a Python virtual environment, installs the
Tectonic LaTeX compiler, and then asks you for the three values above. It checks the Groq key
against the API as you type it, so a wrong paste gets caught right away. When it finishes it runs a
quick self-check so you can see everything is wired up.

The installer also registers a systemd user service, enables it and starts it. Until you have
onboarded, the bot runs in setup mode: it answers `/onboard` and `/help` and nothing else. It turns
on lingering so the service can keep running after you log out and across reboots.

If you are scripting the install or have no terminal to type into, pass `--non-interactive` and set
`CVFLOW_BOT_TOKEN` and `CVFLOW_LLM_KEY` in the environment. Pass `--no-services` to skip the
systemd setup.

### Onboard yourself

The bot needs to know who you are before it can rank jobs or tailor a resume. The easy way is to
do it over Telegram: the bot is already running, so message it `/onboard` and attach your resume as
a PDF or DOCX. It reads your resume, builds the profile and a compile-ready LaTeX master resume,
and asks you to confirm a few details. When it finishes, the bot picks up the new profile on its
own; there is nothing to restart.
Remember that a scanned PDF (an image of a page) has no text to read, so export a text-based file.

You can also do it from the command line without the bot running:

```bash
cd ~/cv-flow && .venv/bin/cvflow onboard path/to/your-resume.pdf
```

If you would rather fill things in by hand, the files under `profile/` and `resume/master.tex` are
yours to edit directly. `src/cvflow/data/config.example.yaml` documents every setting in `config.yaml`.

### Check it over and run

Run the self-check any time to confirm the config, profile, and resume all hold together:

```bash
cd ~/cv-flow && .venv/bin/python -m cvflow.checkup
```

The installer already started the bot. To manage it:

```bash
systemctl --user restart cvflow.service    # restart after a config change
systemctl --user status cvflow.service     # is it running
journalctl --user -u cvflow.service -f      # watch the logs
```

Send your bot `/help` on Telegram and you are set. Day-to-day use is covered below.

## Use

Once the bot is running and you have onboarded, everything happens in your Telegram chat with it.
Here is the shape of a normal day and the commands you have.

### The daily digest

At the time you set (08:00 by default), the bot searches the job boards, ranks what it finds
against your profile, and sends you a short list. Each job shows its title, company, how old the
posting is, and where it ranked. Below the list is a row of buttons so you can act without typing.

If a board was unreachable that day, the digest says so rather than quietly dropping it. If you
want a short "still running" note every so often as well, set `heartbeat_interval_minutes` to how
many minutes apart they should be; it is off (0) by default.

### Picking a job

To tailor your resume for a job, tap its **Tailor** button, or type `/tailor 2` for the second job
in the last list. A bare `2` works too. The bot rewrites your LaTeX resume to fit that posting,
compiles it, and sends back the PDF along with a plain-language summary of what it changed and why.
It rewords what you wrote and blocks new numbers, tools and seniority claims, but read the
summary and the PDF before you send it. If the posting wants something your profile does not cover,
the summary tells you instead of making it up.

To hide a job you are not interested in, tap **Skip** or type `/skip 2`. You can skip several at
once: `/skip 2 4` or `/skip 2-4`.

You review and submit every application yourself. The bot does not apply for you.

### Commands

- `/discover` runs a job hunt right now instead of waiting for the daily one.
- `/tailor N` tailors your resume for job N from the last list.
- `/skip N` hides job N. Ranges and lists work: `/skip 2 4`, `/skip 2-4`.
- `/jobs [open|tailored|all]` shows your backlog, freshly numbered. With no argument it shows the
  open jobs; `tailored` shows ones you have already tailored, `all` shows everything.
- `/status` shows a count of how many jobs are in each state.
- `/onboard` starts onboarding again; attach a resume to rebuild your profile.
- `/help` lists the commands.

The numbers in a command always refer to the last list the bot showed you, so run `/jobs` first if
you are not sure what is what.

### How jobs age out

A job you have not tailored drops off the backlog after about three weeks (the `retention_days`
setting, 21 by default). This keeps the list to things still worth applying for. A job you have
tailored stays as history and does not expire.

### Tuning what you see

Most of how the bot behaves lives in `config.yaml`: which boards and search terms it uses, your
salary floor and years of experience, how much weight fit gets versus pay, and which role families
to surface first. `src/cvflow/data/config.example.yaml` explains each setting. After you change it, restart the
bot:

```bash
systemctl --user restart cvflow.service
```

If the bot ever goes quiet or behaves oddly, the self-check is the first place to look:

```bash
cd ~/cv-flow && .venv/bin/python -m cvflow.checkup
```
