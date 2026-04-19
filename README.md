# pyat — Pyaterochka cart automation

Playwright-based Python клиент для внутреннего API доставки «Пятёрочки»
(`5d.5ka.ru`). Работает через реальный браузерный контекст Chromium, чтобы
обходить Shape Security / F5 антибот, который сидит перед API — чистые
HTTP-клиенты (`httpx`, `curl`, даже `curl_cffi` с Chrome impersonation)
получают 502/403 на edge.

## Возможности

- Каталог: категории, товары в категории, поиск, карточка товара.
- Корзина: получить состав, сводку, добавить / изменить / удалить позицию.
- Магазины: поиск ближайшего магазина доставки по координатам, геокодинг.
- Способы оплаты.
- Автоматическое обновление JWT из `/api/auth/session/` при 401.

### Чего нет

- **Оформления заказа** (`create_order`, выбор слота, оплата) — допиливать
  через свежий HAR с реальным заказом.
- Автоматизации SMS-логина — нужно интерактивно через `login.py`.

## Требования

- Python 3.11+
- Chromium через Playwright (ставится одной командой, см. ниже)
- Активный аккаунт на 5ka.ru с хотя бы одной корзиной в статусе «in_action»
  (создаётся автоматически, когда кладёшь первый товар через сайт)

## Установка

```bash
git clone <repo-url> pyat
cd pyat
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/playwright install chromium
```

## Настройка

1. Скопируй шаблон окружения:
   ```bash
   cp .env.example .env
   ```
2. Залогинься один раз — откроется окно Chromium, введи номер и SMS, потом
   нажми Enter в терминале:
   ```bash
   .venv/bin/python login.py
   ```
   После этого в корне появится `state.json` с cookies сессии.
3. Узнай SAP-код магазина доставки по координатам:
   ```python
   from client import PyaterochkaClient
   with PyaterochkaClient(headless=True) as p:
       # find_store требует JWT, а JWT — залогиненной сессии
       # если выдаёт 401 — сначала login.py
       print(p.find_store(lat=55.751244, lon=37.618423))
   ```
   Пропиши полученный `sap_code` в `.env` как `PYAT_STORE_SAP`.

## Использование

### Мини-демо

```bash
.venv/bin/python example.py
```

Покажет текущую корзину, найдёт «молоко» и выведет способы оплаты.

### Быстро добавить товар

```bash
.venv/bin/python add.py 412 0.6 кг                       # одну позицию
.venv/bin/python add.py 412:0.6:кг 3357066:1:шт          # несколько за раз
```

### В своём коде

```python
from client import PyaterochkaClient

with PyaterochkaClient(headless=True, store_sap="XXXX") as p:
    # поиск
    for pr in p.search("шампиньоны", limit=5).get("products", []):
        print(pr["plu"], pr["name"], pr["prices"]["regular"])

    # добавить в корзину
    p.add_item(plu=412, qty=0.6, uom="кг")

    # посмотреть корзину
    summary = p.cart_summary()
    print(f"Итого: {summary['final_sum']} ₽, позиций: {summary['items_count']}")
    for item in p.cart_items():
        print(item["product_plu"], item["name"], item["quantity"], item["uom"])
```

Полный перечень методов см. в `client.py` и инструкциях для агентов в
`CLAUDE.md`.

## Структуры данных

Кратко — полное описание в `CLAUDE.md`.

- **Product** (`search` / `category_products`): `plu`, `name`,
  `uom` (`"шт"` | `"кг"`), `step`, `prices.regular`, `is_available`. Цены —
  строки, парсить перед арифметикой.
- **Cart** (`p.cart()`): реальные позиции — в `cart()['basket']['items']`.
  Верхнеуровневый `products` всегда `null`. Используй `p.cart_items()` /
  `p.cart_summary()`.

## Troubleshooting

- `session/ вернул 200, но user пустой` — cookies протухли. Запусти
  `.venv/bin/python login.py`.
- `502 Bad Gateway` на `5d.5ka.ru` — Shape отсёк запрос. Чаще всего
  `state.json` битый или user-agent разошёлся — пересоздай логином.
- Ошибка про Chromium — `.venv/bin/playwright install chromium`.
- `store_sap не задан` — пропиши `PYAT_STORE_SAP` в `.env` или передай
  `store_sap=` в конструктор.

## Безопасность и приватность

- `state.json`, `cookies.json`, `.env` — содержат активную сессию и токены.
  Они уже в `.gitignore`. **Никогда не коммить их и не шарь.**
- Если случайно коммитнул — сразу разлогинь сессию в профиле на сайте и
  пересоздай логином.

## Дисклеймер

Этот клиент использует **внутренние, недокументированные эндпоинты**
Пятёрочки. Они не являются публичным API — могут измениться или перестать
работать в любой момент, а их использование может нарушать условия
обслуживания сервиса.

Проект — для личной автоматизации своей корзины в образовательных целях.
Не использовать для парсинга, реселла, массовых запросов или любых
коммерческих целей. Вы несёте полную ответственность за использование.

Проект никак не связан с ООО «Агроторг» / X5 Retail Group.

## Лицензия

[MIT](LICENSE)
