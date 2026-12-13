"""Composition root: build the real services from config and run the bot.

``build_services`` wires storage, knowledge, discovery, the resume tailor and
the notifier into the two blocking run callables the handlers and scheduler
share. Nothing here talks to the network at build time, the LLM clients and
the notifier only reach out when a run actually happens.
"""

from __future__ import annotations

import logging
import os
from typing import Any

from telegram.error import InvalidToken

from cvflow.app.bot import build_application
from cvflow.app.commands import SETUP_HINT, Services
from cvflow.app.logs import configure_logging
from cvflow.app.notify import TelegramNotifier
from cvflow.app.scheduler import build_scheduler
from cvflow.config import Config, ConfigError, load_config
from cvflow.engine import (
    NotOnboardedError,
    OnboardRunner,
    build_engine,
    chat_client,
    frontier_provider,
)
from cvflow.plan import UNLIMITED

__all__ = [
    "NotOnboardedError", "OnboardRunner", "build_services", "build_setup_services",
    "load_services", "main",
]

# The shared names stay importable from here for older callers.
_chat_client = chat_client
_frontier_provider = frontier_provider


def _telegram(config: Config) -> Any:
    if config.telegram is None:
        raise ConfigError(
            "config.yaml has no telegram section. Add telegram.bot_token and "
            "telegram.authorized_user_id to use the bot."
        )
    return config.telegram


def build_services(config: Config, config_path: str = "config.yaml") -> Services:
    tg = _telegram(config)
    notify = TelegramNotifier(tg.bot_token, tg.authorized_user_id)
    engine = build_engine(config, config_path, limits=UNLIMITED, notify=notify)
    if not engine.ready:
        raise NotOnboardedError()
    return Services(
        store=engine.store,
        onboard=engine.onboard,
        notify=notify,
        discover=engine.discover,
        tailor=engine.tailor,
        authorized_user_id=tg.authorized_user_id,
    )


def _not_onboarded(*_args: Any) -> Any:
    raise NotOnboardedError()


def build_setup_services(config: Config, config_path: str = "config.yaml") -> Services:
    """Services for a fresh install: only /onboard and /help do anything yet."""
    tg = _telegram(config)
    engine = build_engine(config, config_path, limits=UNLIMITED)
    return Services(
        store=engine.store,
        onboard=engine.onboard,
        notify=TelegramNotifier(tg.bot_token, tg.authorized_user_id),
        discover=_not_onboarded,
        tailor=_not_onboarded,
        authorized_user_id=tg.authorized_user_id,
        ready=False,
    )


def _build(config_path: str) -> Services:
    config = load_config(config_path)
    try:
        return build_services(config, config_path=config_path)
    except NotOnboardedError:
        return build_setup_services(config, config_path=config_path)


# Swapped in place on reload so the handlers and the scheduler, which hold the
# same Services object, see the new pipeline. The locks stay put.
_RELOADED = ("store", "notify", "discover", "tailor", "onboard", "ready")


def load_services(config_path: str = "config.yaml") -> Services:
    """Build the bot's services, in setup mode when nothing is onboarded yet."""
    services = _build(config_path)

    def _reload() -> None:
        fresh = _build(config_path)
        for name in _RELOADED:
            setattr(services, name, getattr(fresh, name))

    services.reload = _reload
    return services


def main() -> None:  # pragma: no cover (the composition is tested; polling is not)
    config_path = os.environ.get("CVFLOW_CONFIG", "config.yaml")
    config = load_config(config_path)
    if config.telegram is None:
        raise SystemExit(
            "config.yaml has no telegram section, so the bot cannot start. Add "
            "telegram.bot_token and telegram.authorized_user_id, or use `cvflow desktop`."
        )
    tg = config.telegram
    configure_logging(
        secrets=[
            tg.bot_token,
            config.llm.distillation.api_key,
            config.llm.tailoring.api_key,
        ]
    )
    services = load_services(config_path)

    async def _start_scheduler(app: Any) -> None:
        build_scheduler(
            services,
            app.bot,
            chat_id=tg.authorized_user_id,
            schedule=config.schedule,
        ).start()
        if not services.ready:
            try:
                await app.bot.send_message(tg.authorized_user_id, SETUP_HINT)
            except Exception as exc:  # noqa: BLE001 (the user may not have opened the chat yet)
                logging.getLogger("cvflow.bot").warning("could not send the setup hint: %s", exc)

    application = build_application(
        tg.bot_token, services, post_init=_start_scheduler
    )
    try:
        application.run_polling()
    except InvalidToken:
        # The library's own message quotes the token; keep it out of the journal.
        raise SystemExit(
            "Telegram rejected the bot token. Check telegram.bot_token in config.yaml."
        ) from None
