"""Kleine Hilfe fuer start.bat und demo.bat (funktioniert auf deutschem und englischem Windows gleich).

    python -m scripts.bereit offen 8000    Exit-Code 0, wenn auf dem Port schon etwas laeuft, sonst 1
    python -m scripts.bereit warte 8000    wartet bis zu 30 Sekunden, bis der Server auf /health antwortet
"""
import socket
import sys
import time
import urllib.request

HOST = "127.0.0.1"


def port_offen(port: int, host: str = HOST) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


def warte_auf_server(port: int, sekunden: float = 30, pause: float = 0.5) -> bool:
    ende = time.monotonic() + sekunden
    while time.monotonic() < ende:
        try:
            with urllib.request.urlopen(f"http://{HOST}:{port}/health", timeout=2) as r:
                if r.status == 200:
                    return True
        except OSError:              # Server startet noch (Verbindung abgelehnt) -> kurz warten
            pass
        time.sleep(pause)
    return False


def main(args: list[str]) -> int:
    if len(args) != 2 or args[0] not in ("offen", "warte") or not args[1].isdigit():
        print(__doc__)
        return 2
    befehl, port = args[0], int(args[1])
    ok = port_offen(port) if befehl == "offen" else warte_auf_server(port)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
