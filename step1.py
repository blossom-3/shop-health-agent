import csv
from pathlib import Path

BASE = Path(__file__).parent
DATA = BASE / "data"
OUT = BASE / "output"
OUT.mkdir(exist_ok=True)

with (DATA / "ecommerce_orders.csv").open(encoding="utf-8-sig") as f:
    orders = list(csv.DictReader(f))

def goods_amount(o):
    return float(o["unit_price"]) * int(o["quantity"]) * (1 - float(o["discount_pct"]) / 100)

gmv = sum(goods_amount(o) for o in orders)
refund = sum(goods_amount(o) for o in orders if o["order_status"] == "Returned")
rate = refund / gmv * 100

lines = [
    f"订单数: {len(orders)}",
    f"GMV: {gmv:.2f}",
    f"退货金额: {refund:.2f}",
    f"退货率: {rate:.2f}%",
]
text = "\n".join(lines)

(OUT / "summary.txt").write_text(text, encoding="utf-8")
print(text)
