import ssl
from pathlib import Path

import certifi


def max_ssl_context(extra_ca_path: str) -> ssl.SSLContext:
    """Доверяем системным и certifi-центрам и добавляем корень Минцифры для platform-api2.max.ru.

    Проверку сертификатов не отключаем.
    """
    context = ssl.create_default_context(cafile=certifi.where())
    path = Path(extra_ca_path)
    if path.is_file():
        context.load_verify_locations(cafile=str(path))
    return context
