from html import escape

from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.db import get_db
from app.services.settings_store import public_copy

router = APIRouter()


def _page(title: str, body: str) -> HTMLResponse:
    safe_title = escape(title)
    document = f"""<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{safe_title}</title>
  <style>
    body {{ font-family: Georgia, serif; max-width: 680px; margin: 32px auto; padding: 0 16px; color: #24180f; line-height: 1.55; }}
    a {{ color: #6d4a1e; }}
    h1 {{ font-weight: 500; }}
    .text {{ white-space: pre-wrap; }}
  </style>
</head>
<body>
{body}
<p><a href="/legal/requisites">Реквизиты</a> · <a href="/legal/terms">Соглашение</a> · <a href="/legal/privacy">Конфиденциальность</a></p>
</body>
</html>"""
    return HTMLResponse(document)


@router.get("/legal/requisites", response_class=HTMLResponse)
def requisites(db: Session = Depends(get_db)) -> HTMLResponse:
    data = public_copy(db)
    body = (
        f"<p>{escape(data['app_name'])}</p>"
        "<h1>Реквизиты самозанятого</h1>"
        "<p>Исполнитель оказывает цифровую услугу: доступ к раскладам карт в мини-приложении.</p>"
        f"<p><strong>ФИО</strong><br>{escape(data['owner_name'])}</p>"
        f"<p><strong>ИНН</strong><br>{escape(data['owner_inn'])}</p>"
        f"<p><strong>Контакт</strong><br>{escape(data['support_contact'])}</p>"
    )
    return _page(f"Реквизиты — {data['app_name']}", body)


@router.get("/legal/terms", response_class=HTMLResponse)
def terms(db: Session = Depends(get_db)) -> HTMLResponse:
    data = public_copy(db)
    body = f"<h1>Пользовательское соглашение</h1><p class=\"text\">{escape(data['terms_text'])}</p>"
    return _page(f"Соглашение — {data['app_name']}", body)


@router.get("/legal/privacy", response_class=HTMLResponse)
def privacy(db: Session = Depends(get_db)) -> HTMLResponse:
    data = public_copy(db)
    body = f"<h1>Политика конфиденциальности</h1><p class=\"text\">{escape(data['privacy_text'])}</p>"
    return _page(f"Конфиденциальность — {data['app_name']}", body)
