from sqlalchemy.orm import Session

from app.models import Setting
from app.services.content import DEFAULT_SETTINGS, render_template


def all_settings(db: Session) -> dict[str, str]:
    stored = {row.key: row.value for row in db.query(Setting).all()}
    merged = dict(DEFAULT_SETTINGS)
    merged.update(stored)
    return merged


def get_setting(db: Session, key: str, default: str | None = None) -> str:
    row = db.get(Setting, key)
    if row is not None:
        return row.value
    if key in DEFAULT_SETTINGS:
        return DEFAULT_SETTINGS[key]
    return default or ""


def set_setting(db: Session, key: str, value: str) -> None:
    row = db.get(Setting, key)
    if row is None:
        db.add(Setting(key=key, value=value))
    else:
        row.value = value


def public_copy(db: Session) -> dict[str, str]:
    data = all_settings(db)
    values = {
        "owner_name": data.get("owner_name", ""),
        "owner_inn": data.get("owner_inn", ""),
        "support_contact": data.get("support_contact", ""),
    }
    return {
        "app_name": data["app_name"],
        "welcome_text": data["welcome_text"],
        "support_contact": data["support_contact"],
        "owner_name": data["owner_name"],
        "owner_inn": data.get("owner_inn", ""),
        "terms_text": render_template(data["terms_text"], values),
        "privacy_text": render_template(data["privacy_text"], values),
        "maintenance_mode": data["maintenance_mode"].lower() == "true",
        "maintenance_message": data["maintenance_message"],
        "disclaimer": data["disclaimer"],
        "help_text": data["help_text"],
    }
