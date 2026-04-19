"""Одноразовый скрипт: импортирует cookies.json (Cookie-Editor) в state.json (Playwright)."""
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "https://5ka.ru"


def main() -> None:
    raw = json.loads(Path("cookies.json").read_text())
    items = raw if isinstance(raw, list) else raw.get("cookies", [])

    # Playwright cookies format
    pw_cookies = []
    for c in items:
        name, value = c.get("name"), c.get("value")
        if not name or value is None:
            continue
        domain = c.get("domain") or ".5ka.ru"
        ss = (c.get("sameSite") or "lax").lower()
        ss_map = {
            "strict": "Strict", "lax": "Lax", "none": "None",
            "no_restriction": "None", "unspecified": "Lax",
        }
        entry = {
            "name": name,
            "value": value,
            "domain": domain,
            "path": c.get("path", "/"),
            "httpOnly": bool(c.get("httpOnly", False)),
            "secure": bool(c.get("secure", True)),
            "sameSite": ss_map.get(ss, "Lax"),
        }
        if c.get("expirationDate"):
            entry["expires"] = float(c["expirationDate"])
        pw_cookies.append(entry)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context()
        ctx.add_cookies(pw_cookies)
        page = ctx.new_page()
        page.goto(BASE + "/profile/", wait_until="domcontentloaded")
        # проверяем, что мы залогинены
        r = ctx.request.get(
            BASE + "/api/auth/session/",
            headers={"accept": "application/json", "referer": BASE + "/"},
        )
        data = r.json() if r.ok else {}
        user = data.get("user") or {}
        if user.get("name"):
            print(f"✓ Залогинен как: {user['name']} (x5id={user.get('x5id')})")
        else:
            print(f"✗ Не залогинен. Ответ session/: {str(data)[:200]}")
        ctx.storage_state(path="state.json")
        print("✓ state.json сохранён")
        browser.close()


if __name__ == "__main__":
    main()
