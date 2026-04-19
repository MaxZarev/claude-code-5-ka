from __future__ import annotations

import json
import os
import uuid
from pathlib import Path
from typing import Any, Literal

from dotenv import load_dotenv
from playwright.sync_api import BrowserContext, Playwright, sync_playwright

load_dotenv()

BASE_5D = "https://5d.5ka.ru"
BASE_5KA = "https://5ka.ru"


class PyaterochkaClient:
    def __init__(
        self,
        state_path: str | Path | None = None,
        device_id: str | None = None,
        session_id: str | None = None,
        store_sap: str | None = None,
        cart_id: str | None = None,
        app_version: str = "0.1.1.dev",
        tenant_id: str = "TC5",
        headless: bool = True,
    ) -> None:
        self.state_path = Path(state_path or os.environ.get("PYAT_STATE", "state.json"))
        self.device_id = device_id or os.environ.get("PYAT_DEVICE_ID") or str(uuid.uuid4())
        self.session_id = session_id or os.environ.get("PYAT_SESSION_ID") or str(uuid.uuid4())
        self.store_sap = store_sap or os.environ.get("PYAT_STORE_SAP")
        self.cart_id = cart_id or os.environ.get("PYAT_CART_ID")
        self.app_version = app_version
        self.tenant_id = tenant_id
        self._headless = headless

        self._pw: Playwright | None = None
        self._browser = None
        self._context: BrowserContext | None = None
        self._jwt: str | None = None

    # ---------- lifecycle ----------

    def start(self) -> "PyaterochkaClient":
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(headless=self._headless)
        kwargs: dict[str, Any] = {
            "user_agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/144.0.0.0 Safari/537.36"
            ),
            "viewport": {"width": 1440, "height": 900},
            "locale": "ru-RU",
        }
        if self.state_path.exists():
            kwargs["storage_state"] = str(self.state_path)
        self._context = self._browser.new_context(**kwargs)
        return self

    def login_interactive(self) -> None:
        """Открыть окно браузера, дать пользователю залогиниться, сохранить state."""
        if self._context is None:
            raise RuntimeError("start() не вызван")
        page = self._context.new_page()
        page.goto(f"{BASE_5KA}/profile/", wait_until="domcontentloaded")
        print(">>> Залогинься в открывшемся окне, потом нажми Enter здесь")
        input()
        self.save_state()
        page.close()

    def save_state(self) -> None:
        if self._context is None:
            return
        self._context.storage_state(path=str(self.state_path))

    def close(self) -> None:
        if self._context:
            self.save_state()
            self._context.close()
        if self._browser:
            self._browser.close()
        if self._pw:
            self._pw.stop()

    def __enter__(self) -> "PyaterochkaClient":
        return self.start()

    def __exit__(self, *exc: Any) -> None:
        self.close()

    # ---------- transport ----------

    def _ensure_jwt(self) -> str:
        if self._jwt:
            return self._jwt
        assert self._context
        # дёрнем /api/auth/session/ — вернёт свежий токен
        r = self._context.request.get(
            f"{BASE_5KA}/api/auth/session/",
            headers={"accept": "application/json", "referer": BASE_5KA + "/"},
        )
        if not r.ok:
            raise RuntimeError(f"session/ вернул {r.status}: {r.text()[:200]}")
        data = r.json()
        token = (data.get("user") or {}).get("token")
        if not token:
            raise RuntimeError(
                "В /api/auth/session/ нет токена — cookies протухли. "
                "Удали state.json и запусти login_interactive()."
            )
        self._jwt = token
        return token

    def _headers(self) -> dict[str, str]:
        return {
            "accept": "application/json, text/plain, */*",
            "accept-language": "ru,en;q=0.9",
            "content-type": "application/json",
            "origin": BASE_5KA,
            "referer": BASE_5KA + "/",
            "x-authorization": self._ensure_jwt(),
            "x-device-id": self.device_id,
            "x-session-id": self.session_id,
            "x-platform": "webapp",
            "x-app-version": self.app_version,
            "x-tenant-id": self.tenant_id,
        }

    def _req(self, method: str, url: str, **kw: Any) -> Any:
        assert self._context
        kw.setdefault("headers", self._headers())
        r = self._context.request.fetch(url, method=method, **kw)
        if r.status == 401:
            self._jwt = None
            kw["headers"] = self._headers()
            r = self._context.request.fetch(url, method=method, **kw)
        if not r.ok:
            raise RuntimeError(f"{method} {url} → {r.status}: {r.text()[:300]}")
        ct = r.headers.get("content-type", "")
        return r.json() if ct.startswith("application/json") else r.text()

    # ---------- geo & store ----------

    def find_store(self, lat: float, lon: float) -> dict:
        return self._req(
            "GET",
            f"{BASE_5D}/api/orders/v1/orders/stores/?lon={lon}&lat={lat}",
        )

    def geocode(self, lat: float, lon: float) -> dict:
        return self._req("GET", f"{BASE_5KA}/api/maps/geocode/?geocode={lat},{lon}")

    # ---------- catalog ----------

    def categories(self) -> list[dict]:
        sap = self._sap()
        return self._req(
            "GET",
            f"{BASE_5D}/api/catalog/v3/stores/{sap}/categories?mode=delivery&include_subcategories=1&include_restrict=true",
        )

    def category_products(self, category_id: str, limit: int = 30, offset: int = 0,
                          order_by: str = "popularity") -> dict:
        sap = self._sap()
        return self._req(
            "GET",
            f"{BASE_5D}/api/catalog/v2/stores/{sap}/categories/{category_id}/products"
            f"?mode=delivery&include_restrict=true&order_by={order_by}&limit={limit}&offset={offset}",
        )

    def product(self, plu: int | str) -> dict:
        sap = self._sap()
        return self._req(
            "GET",
            f"{BASE_5D}/api/catalog/v2/stores/{sap}/products/{plu}?mode=delivery&include_restrict=true",
        )

    def search(self, q: str, limit: int = 12) -> dict:
        sap = self._sap()
        from urllib.parse import quote
        return self._req(
            "GET",
            f"{BASE_5D}/api/catalog/v3/stores/{sap}/search?mode=delivery&include_restrict=true&q={quote(q)}&limit={limit}",
        )

    def promotions(self) -> dict:
        sap = self._sap()
        return self._req(
            "GET",
            f"{BASE_5D}/api/catalog/v2/stores/{sap}/promotions?mode=delivery&include_subcategories=1&include_restrict=true",
        )

    # ---------- cart / orders ----------

    def active_orders(self) -> dict:
        return self._req("GET", f"{BASE_5D}/api/orders/v3/orders/?in_action=true")

    def cart(self) -> dict:
        return self._req("GET", f"{BASE_5D}/api/orders/v6/orders/{self._cart()}/")

    def cart_items(self) -> list[dict]:
        """Позиции корзины из cart()['basket']['items'].

        Ключ верхнего уровня 'products' в ответе всегда null — реальные товары
        лежат в basket.items. Эта обёртка возвращает их сразу списком.
        """
        basket = self.cart().get("basket") or {}
        return basket.get("items") or []

    def cart_summary(self) -> dict:
        """Короткая сводка корзины: сумма, скидка, кол-во позиций, адрес."""
        c = self.cart()
        basket = c.get("basket") or {}
        return {
            "cart_id": c.get("id"),
            "items_count": len(basket.get("items") or []),
            "total_sum": basket.get("total_sum"),      # товары без доставки
            "final_sum": basket.get("final_sum"),      # итог с доставкой
            "total_discount": basket.get("total_discount"),
            "address": c.get("address"),
            "sap_code": c.get("sap_code"),
        }

    def add_item(self, plu: int | str, qty: float = 1, uom: Literal["шт", "кг"] = "шт") -> dict:
        return self._req(
            "POST",
            f"{BASE_5D}/api/orders/v5/orders/{self._cart()}/item/",
            data=json.dumps({"plu": int(plu), "qty": qty, "uom": uom}),
        )

    def update_qty(self, plu: int | str, qty: float) -> dict:
        return self._req(
            "PUT",
            f"{BASE_5D}/api/orders/v5/orders/{self._cart()}/item/{plu}/",
            data=json.dumps({"qty": qty}),
        )

    def remove_item(self, plu: int | str) -> dict:
        return self._req("DELETE", f"{BASE_5D}/api/orders/v5/orders/{self._cart()}/item/{plu}/")

    def payment_methods(self) -> dict:
        return self._req("GET", f"{BASE_5D}/api/orders/v1/payment-methods")

    # ---------- helpers ----------

    def _sap(self) -> str:
        if not self.store_sap:
            raise RuntimeError("store_sap не задан — вызови find_store(lat, lon) или укажи PYAT_STORE_SAP")
        return self.store_sap

    def _cart(self) -> str:
        if self.cart_id:
            return self.cart_id
        orders = self.active_orders().get("items", [])
        if not orders:
            raise RuntimeError("Нет активной корзины. Добавь товар через сайт хотя бы раз.")
        self.cart_id = orders[0]["id"]
        return self.cart_id
