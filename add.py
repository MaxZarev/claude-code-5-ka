"""Quick CLI: add items to cart. Usage:
    python add.py 412 0.6 кг       # one item
    python add.py 412:0.6:кг 3357066:1:шт   # many items colon-separated

Требует переменную окружения PYAT_STORE_SAP (SAP-код магазина).
"""
import os
import sys

from client import PyaterochkaClient


def parse(args: list[str]) -> list[tuple[int, float, str]]:
    if len(args) == 3 and ":" not in args[0]:
        return [(int(args[0]), float(args[1]), args[2])]
    out = []
    for a in args:
        plu, qty, uom = a.split(":")
        out.append((int(plu), float(qty), uom))
    return out


def main() -> None:
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    store_sap = os.environ.get("PYAT_STORE_SAP")
    if not store_sap:
        sys.exit("PYAT_STORE_SAP не задан. Укажи SAP магазина в .env или окружении.")

    items = parse(sys.argv[1:])
    with PyaterochkaClient(headless=True, store_sap=store_sap) as p:
        for plu, qty, uom in items:
            try:
                r = p.add_item(plu=plu, qty=qty, uom=uom)
                print(f"✓ PLU {plu} x {qty} {uom}  → cart {r.get('total_sum')} ₽")
            except Exception as e:
                print(f"✗ PLU {plu}: {str(e)[:200]}")


if __name__ == "__main__":
    main()
