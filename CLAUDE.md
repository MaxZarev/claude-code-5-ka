# Pyaterochka cart automation

A Playwright-based Python client that talks to the internal Pyaterochka delivery
API (`5d.5ka.ru`) through a real Chromium context — this is required to bypass
the Shape Security / F5 antibot that sits in front of the API. Pure HTTP
clients (httpx, curl, even `curl_cffi` with Chrome impersonation) get 502/403
from the edge.

## Default context

- **Store SAP**: обязательный параметр. Передаётся в `PyaterochkaClient(store_sap=...)`
  или через переменную окружения `PYAT_STORE_SAP`. Получить SAP для нужного
  адреса — через `p.find_store(lat, lon)`.
- **Active cart (`cart_id`)**: auto-detected via `active_orders()`. There is
  one persistent "in_action" order per user — it *is* the cart.
- **Auth**: JWT is pulled from `https://5ka.ru/api/auth/session/` by the
  browser context and injected into the `x-authorization` header. Auto-refreshed
  on 401. Valid ~7 days. Session cookies are stored in `state.json` and live
  weeks.

## Files

- `client.py` — `PyaterochkaClient` class. All API methods.
- `login.py` — one-off interactive login (`headless=False`). Run this if
  `state.json` is stale (any 401 that doesn't self-heal after one refresh, or
  `session/` returns empty user).
- `import_cookies.py` — import `cookies.json` (Cookie-Editor format) into
  `state.json`. Not normally needed.
- `add.py` — quick CLI for adding items: `python add.py 412 0.6 кг`.
- `example.py` — minimal demo (cart, search, payment_methods).
- `state.json` — persisted Playwright browser state (cookies, storage).
  **Do not commit.** Already in `.gitignore`.
- `.env` — required overrides (`PYAT_STORE_SAP`, опционально `PYAT_CART_ID`,
  `PYAT_DEVICE_ID`, `PYAT_SESSION_ID`). Шаблон — `.env.example`.

## Running

```bash
.venv/bin/python example.py           # smoke test
.venv/bin/python add.py 412 0.6 кг    # add 600g mushrooms
```

Use `.venv/bin/python` — Playwright + deps are installed there, not in system
Python.

## Client API (what Claude should use)

```python
from client import PyaterochkaClient

with PyaterochkaClient(headless=True, store_sap="XXXX") as p:
    p.categories()                          # list top-level categories
    p.category_products(category_id, limit=100)  # products in a category
    p.search("молоко", limit=10)            # full-text search
    p.product(plu)                          # product details

    p.cart()                                # full cart payload (see structure below)
    p.cart_items()                          # list позиций (basket.items) — используй это
    p.cart_summary()                        # dict: cart_id, items_count, total_sum, final_sum, discount, address
    p.active_orders()                       # list cart-like orders
    p.add_item(plu, qty, uom="шт" | "кг")   # add to cart
    p.update_qty(plu, qty)                  # change quantity
    p.remove_item(plu)                      # remove
    p.payment_methods()                     # SBP / SberPay / card

    p.find_store(lat, lon)                  # find nearest delivery store
    p.geocode(lat, lon)                     # address lookup
```

## Data structures

**Product** (in `search` / `category_products` responses, key: `products`):
```
plu: int
name: str
uom: "шт" | "кг"
step: float          # min qty increment (0.3 for most весовые)
prices: {regular: "139.99", discount: ...}
is_available: bool
```
**Not** `plu_code` — just `plu`.

**Cart** (`p.cart()` returns):
```
id: str                # cart_id
total_sum: str         # верхнеуровневая сумма (может расходиться с basket)
products: None         # ← НЕ используй, в актуальном API всегда null
address: {...}
status, payment_type, delivery_date, ...
basket: {
    total_sum: str         # сумма товаров без доставки
    final_sum: str         # итог с доставкой — показывать пользователю
    total_discount: str
    basket_status: str
    items: [                # ← реальные позиции корзины здесь
        {
            product_plu: int
            name: str
            quantity: str    # строка, парси перед арифметикой
            uom: "шт" | "кг"
            price_reg: str
            price_promo: str
            total: str
            step: str
            ...
        }, ...
    ]
}
```
Чтобы получить позиции — `cart()['basket']['items']`, не `cart()['products']`.

**Categories** (`p.categories()` returns):
```
[
  {id: "251C12886", name: "Овощи, фрукты, орехи",
   categories: [{id: "251C13100", name: "Овощи, зелень, грибы"}, ...]},
  ...
]
```
Top-level categories have a nested `categories` list for subcategories.

### Key category IDs (общие для всех магазинов, можно запомнить)

- `251C12884` Готовая еда
- `251C12886` Овощи, фрукты, орехи → `251C13100` Овощи, зелень, грибы
  | `251C13101` Фрукты, ягоды | `251C13102` Орехи, сухофрукты
- `251C12887` Молочная продукция и яйцо
- `251C12888` Хлеб и выпечка
- `251C12889` Мясо, птица, колбасы
- `251C12890` Рыба и морепродукты
- `251C12900` Сладости | `251C12901` Снеки | `251C12902` Бакалея
- `251C12903` Замороженные | `251C12904` Вода и напитки
- `251C12905` Здоровый выбор | `251C12906` Для детей
- `251C12908` Красота, гигиена, аптека

Use `p.categories()` to get fresh IDs if the user asks for a category not
listed here.

## Shopping flow (how Claude should handle user requests)

The user asks things like "добавь шампиньоны", "что есть из овощей?",
"немного картошки и моркови". Default flow:

1. **Search first** (`p.search(query)`). If the query is specific enough
   (brand + name), search is fastest.
2. **If search results don't match the intent** (e.g., user wants fresh veg
   but search returns spices), fall back to browsing the right category via
   `p.category_products(category_id, limit=100)` and filter by name
   substring. The search index is biased toward brand products, not fresh
   produce.
3. **Show the user a short list** (PLU, name, price, uom) — always include
   PLU so they can reference it.
4. **Confirm before adding** unless the user's intent is unambiguous
   (they said a specific product name and quantity).

### Quantity defaults for vague requests

When the user says "немного" / "чуть-чуть" / "на пробу" without a weight:

- Весовые (uom="кг"): default **0.3-0.6 кг**. Step is usually 0.3, check
  `product.step` if adding less.
- Штучные (uom="шт"): default **1 шт**. If the user says "пара" → 2.
- For root vegetables (картофель, свёкла) "немного" ≈ **0.5-0.6 кг**.
- For leafy/small produce (морковь, чеснок) "немного" ≈ **0.3 кг**.
- For mushrooms, tomatoes "немного" ≈ **0.3-0.5 кг**.

Always tell the user the weight you picked so they can adjust.

### Handling out-of-stock

If a desired product isn't in `category_products` results with
`is_available=True`, tell the user honestly ("нет в наличии в этом магазине")
and offer alternatives from the same category. Don't pretend to add things
that don't exist.

### Batch additions

Prefer one `with PyaterochkaClient(...)` block with multiple `add_item` calls
inside — browser startup is the slow part (~2 sec), actual API calls are fast.

## Known limitations

- **No checkout.** `create_order`, slot selection, payment confirmation are
  not implemented. The user has to finish the order on the website manually.
  If they want this added, they need to record a new HAR capturing a full
  real order from cart → payment.
- **No login automation.** SMS login requires interactive browser. Use
  `login.py` when cookies expire.
- **Single store per client instance.** Multi-store support requires creating
  separate clients (или переинициализация с другим `store_sap`).

## Troubleshooting

- `session/ вернул 200 но user пустой` — cookies expired, run
  `.venv/bin/python login.py`.
- `502 Bad Gateway` on `5d.5ka.ru` — Shape antibot rejected the request.
  Should not happen via Playwright; if it does, the `state.json` is probably
  corrupt or the user-agent doesn't match. Re-run `login.py`.
- Any exception about Chromium — `.venv/bin/playwright install chromium`.

## Rules for Claude

- Always operate on the **persistent cart** (`cart_id` auto-discovered). Never
  create a new order unless explicitly asked.
- Never call `remove_item` on things the user didn't ask to remove. When
  demonstrating something, use explicit test PLUs and remove them
  immediately after.
- Show running cart total after each batch of additions.
- Prices in responses are strings (`"139.99"`) — parse before arithmetic.
- Use the user's language (Russian) in output.
- If the user wants to see what's in a category, prefer summarizing into
  groups ("Овощи", "Зелень", "Грибы") rather than dumping 60+ lines.
