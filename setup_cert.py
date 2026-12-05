"""Скачивает корневой сертификат Минцифры, которым подписан GigaChat.

Без него Python не доверяет серверам Сбера. Файл сохраняется в certs/ и используется автоматически.
Запуск:  python setup_cert.py
"""
import sys
import urllib.request

import config

URL = "https://gu-st.ru/content/lending/russian_trusted_root_ca_pem.crt"


def main() -> int:
    if config.GIGACHAT_CA_FILE.exists():
        print(f"Сертификат уже есть: {config.GIGACHAT_CA_FILE}")
        return 0
    config.GIGACHAT_CA_FILE.parent.mkdir(parents=True, exist_ok=True)
    try:
        with urllib.request.urlopen(URL, timeout=30) as r:
            data = r.read()
    except Exception as e:  # noqa: BLE001
        print(f"Не удалось скачать сертификат: {e}")
        print("Скачай вручную с https://www.gosuslugi.ru/crt (корневой сертификат, формат PEM/CRT),")
        print(f"положи как {config.GIGACHAT_CA_FILE}. Либо временно поставь GIGACHAT_VERIFY_SSL=false в .env.")
        return 1
    if b"BEGIN CERTIFICATE" not in data:
        print("Скачанный файл не похож на сертификат. Скачай вручную с https://www.gosuslugi.ru/crt")
        return 1
    config.GIGACHAT_CA_FILE.write_bytes(data)
    print(f"Сертификат сохранён: {config.GIGACHAT_CA_FILE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
