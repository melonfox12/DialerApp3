#!/usr/bin/env python3
"""Rewrite docs/page-before.html from the current GET / HTML (same normalization as test_http)."""

import re
import tempfile
from pathlib import Path

from tests.local_server import LocalServers

ROOT = Path(__file__).resolve().parent.parent


def comparable(body: bytes) -> bytes:
    text = body.replace(b"\r\n", b"\n").decode("utf-8")
    text = text.replace(
        '<button id="enterLiveButton" class="button button-secondary monitor-enter-live" type="button" hidden>Enter live line</button>',
        "",
    )
    text = re.sub(
        r'<script type="application/json" id="vocabulary">.*?</script>',
        "",
        text,
        count=1,
        flags=re.S,
    )
    text = re.sub(
        r'(<script type="module" src=")[^"]+(")',
        r"\1main.js\2",
        text,
        count=1,
    )
    dialogs = re.findall(r"<dialog\b.*?</dialog>", text, flags=re.S)
    text = re.sub(r"<dialog\b.*?</dialog>", "", text, flags=re.S)
    kept = [line.rstrip() for line in text.split("\n") if line.strip()]
    dialog_lines = []
    for dialog in sorted(dialogs):
        dialog_lines.extend(line.rstrip() for line in dialog.split("\n"))
    return "\n".join(kept + dialog_lines).encode("utf-8")


def main():
    with tempfile.TemporaryDirectory() as directory:
        servers = LocalServers(directory).start()
        try:
            status, page, _content_type = servers.request(servers.app_base, "GET", "/")
            if status != 200:
                raise SystemExit(f"GET / returned {status}")
            out = ROOT / "docs" / "page-before.html"
            out.write_bytes(comparable(page))
            print(f"Wrote {out} ({len(page)} bytes raw)")
        finally:
            servers.stop()


if __name__ == "__main__":
    main()