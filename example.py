"""Demo: show cart, search products, list payment methods.

Требует переменную окружения PYAT_STORE_SAP (SAP-код магазина доставки).
Получить можно через p.find_store(lat, lon) — см. README.
"""
import os
import sys

from client import PyaterochkaClient

store_sap = os.environ.get("PYAT_STORE_SAP")
if not store_sap:
    sys.exit("PYAT_STORE_SAP не задан. Укажи SAP магазина в .env или окружении.")

with PyaterochkaClient(headless=True, store_sap=store_sap) as p:
    summary = p.cart_summary()
    print(f"Cart {summary['cart_id']}: {summary['final_sum']} ₽ "
          f"({summary['items_count']} позиций)")
    for it in p.cart_items():
        print(f"  PLU {it.get('product_plu')} | {it.get('name', '?')[:45]} | "
              f"{it.get('quantity')} {it.get('uom')} | {it.get('total')} ₽")

    print("\nSearch 'молоко':")
    for pr in (p.search("молоко", limit=5).get("products") or [])[:5]:
        print(f"  PLU {pr.get('plu')} | {pr.get('name', '?')[:50]} | "
              f"{(pr.get('prices') or {}).get('regular')} ₽/{pr.get('uom')}")

    print("\nPayment methods:")
    for m in p.payment_methods().get("payments", []):
        print(f"  [{m['id']}] {m['type']}: {m['payment_name']}")
