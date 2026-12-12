"""Test-Briefkasten: ein Mini-Mailserver NUR fuer deinen Rechner.

Start:  python -m scripts.mailcatcher        (Fenster offen lassen, beenden mit Strg+C)

- lauscht auf localhost:1025 (so steht es in .env: SMTP_HOST=localhost, SMTP_PORT=1025)
- jede eingehende Mail wird als .eml-Datei in output/mails/ gespeichert
  (Doppelklick oeffnet sie in Outlook/Thunderbird/Windows Mail - mit Anhaengen)
- NICHTS wird weitergeleitet, keine Mail verlaesst den Rechner

Alternative mit Weboberflaeche: Mailpit (docker compose up -d mailpit -> http://localhost:8025)
"""
import re
import time
from datetime import datetime
from email import message_from_bytes
from email.header import decode_header, make_header
from pathlib import Path

from aiosmtpd.controller import Controller

HOST, PORT = "127.0.0.1", 1025
MAIL_DIR = Path("output") / "mails"


class SaveToFolder:
    """aiosmtpd ruft handle_DATA fuer jede empfangene Mail auf."""

    def __init__(self, folder: Path = MAIL_DIR):
        self.folder = Path(folder)

    async def handle_DATA(self, server, session, envelope):
        self.folder.mkdir(parents=True, exist_ok=True)
        msg = message_from_bytes(envelope.content)
        subject = str(make_header(decode_header(msg.get("Subject", "ohne Betreff"))))
        safe = re.sub(r"[^A-Za-z0-9._ -]", "_", subject)[:60]
        path = self.folder / f"{datetime.now():%Y%m%d_%H%M%S_%f}_{safe}.eml"
        path.write_bytes(envelope.content)
        attachments = [part.get_filename() for part in msg.walk() if part.get_filename()]
        print(f"[{datetime.now():%H:%M:%S}] An: {', '.join(envelope.rcpt_tos)} | {subject} | "
              f"Anhaenge: {', '.join(attachments) or '-'} -> {path}", flush=True)
        return "250 OK"


def start(host: str = HOST, port: int = PORT, folder: Path = MAIL_DIR) -> Controller:
    controller = Controller(SaveToFolder(folder), hostname=host, port=port)
    controller.start()
    return controller


if __name__ == "__main__":
    controller = start()
    print(f"Test-Briefkasten laeuft auf {HOST}:{PORT}. Mails landen in {MAIL_DIR.resolve()}", flush=True)
    print("Fenster offen lassen. Beenden mit Strg+C.", flush=True)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        controller.stop()
