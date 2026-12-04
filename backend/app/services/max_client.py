import logging
import os

import httpx

from app.config import Settings, get_settings
from app.tls import max_ssl_context

log = logging.getLogger(__name__)
API = "https://platform-api2.max.ru"


class MaxClient:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    @property
    def enabled(self) -> bool:
        return bool(self.settings.max_bot_token)

    def _request(self, method: str, path: str, *, params: dict | None = None, json: dict | None = None) -> dict | None:
        if not self.enabled or os.getenv("MAX_API_DISABLED") == "true":
            return {} if self.enabled else None
        try:
            with httpx.Client(timeout=20, verify=max_ssl_context(self.settings.russian_ca_path)) as client:
                response = client.request(
                    method,
                    f"{API}{path}",
                    params=params,
                    json=json,
                    headers={"Authorization": self.settings.max_bot_token},
                )
        except httpx.HTTPError:
            log.warning("MAX API request failed: %s %s", method, path)
            return None
        if response.status_code >= 400:
            log.warning("MAX API %s %s -> %s", method, path, response.status_code)
            return None
        if not response.content:
            return {}
        try:
            return response.json()
        except ValueError:
            return {}

    def keyboard(self) -> dict:
        open_button: dict = {"type": "open_app", "text": "Открыть"}
        if self.settings.max_bot_username:
            open_button["web_app"] = self.settings.max_bot_username
        return {
            "type": "inline_keyboard",
            "payload": {
                "buttons": [
                    [open_button],
                    [{"type": "callback", "text": "Помощь", "payload": "help"}],
                ]
            },
        }

    def send_to_user(self, user_id: int, text: str) -> bool:
        result = self._request(
            "POST",
            "/messages",
            params={"user_id": user_id},
            json={"text": text[:4000], "attachments": [self.keyboard()]},
        )
        return result is not None

    def answer_callback(self, callback_id: str, text: str) -> None:
        self._request(
            "POST",
            "/answers",
            params={"callback_id": callback_id},
            json={"message": {"text": text[:4000], "attachments": [self.keyboard()]}},
        )

    def ensure_subscription(self) -> None:
        if not (self.enabled and self.settings.max_auto_subscribe and self.settings.max_webhook_url):
            return
        if not self.settings.max_webhook_secret:
            log.warning("MAX webhook secret is empty, subscription was not created")
            return
        self._request(
            "POST",
            "/subscriptions",
            json={
                "url": self.settings.max_webhook_url,
                "update_types": ["message_created", "bot_started", "message_callback"],
                "secret": self.settings.max_webhook_secret,
            },
        )
