"""Одноразовый скрипт: открывает браузер, ждёт пока залогинишься, сохраняет state.json."""
from playwright.sync_api import sync_playwright

BASE = "https://5ka.ru"


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        ctx = browser.new_context(
            locale="ru-RU",
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/144.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1440, "height": 900},
        )
        page = ctx.new_page()
        page.goto(BASE + "/", wait_until="domcontentloaded")
        print(">>> Залогинься в открывшемся окне браузера (номер → SMS). Потом вернись сюда и нажми Enter.")
        input()

        r = ctx.request.get(
            BASE + "/api/auth/session/",
            headers={"accept": "application/json", "referer": BASE + "/"},
        )
        if r.ok:
            data = r.json()
            user = data.get("user") or {}
            if user.get("name"):
                print(f"✓ Залогинен: {user['name']} (x5id={user.get('x5id')})")
            else:
                print(f"⚠ session/ вернул пустого user: {str(data)[:200]}")
        else:
            print(f"✗ session/ вернул {r.status}")

        ctx.storage_state(path="state.json")
        print("✓ state.json сохранён")
        browser.close()


if __name__ == "__main__":
    main()
