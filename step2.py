import csv
import random
from collections import defaultdict
from pathlib import Path

random.seed(2026)          # 固定随机种子：每次跑结果都一样，方便复核

BASE = Path(__file__).parent
DATA = BASE / "data"
OUT = BASE / "output"

CN = {"Fashion": "服饰", "Electronics": "数码", "Home & Kitchen": "家居", "Beauty": "美妆",
      "Sports": "运动", "Grocery": "食品", "Books": "图书", "Toys": "玩具",
      "Health": "健康", "Automotive": "汽车用品"}
TIER = ["入门款", "主力款", "高端款"]
VALID = {"Delivered", "Shipped", "Returned"}     # 取消单不算收入


def amount(o):
    """单笔成交额 = 单价 × 数量 × (1 - 折扣)"""
    return float(o["unit_price"]) * int(o["quantity"]) * (1 - float(o["discount_pct"]) / 100)


with (DATA / "ecommerce_orders.csv").open(encoding="utf-8-sig") as f:
    rows = list(csv.DictReader(f))

# ---------- 第一步：把 2000 个乱掉的 product_id 归成 30 个商品组 ----------
prices = defaultdict(set)
for o in rows:
    prices[o["category"]].add(float(o["unit_price"]))

cuts = {}                                    # 每个品类按价格切三档
for cat, ps in prices.items():
    ps = sorted(ps)
    cuts[cat] = (ps[len(ps) // 3], ps[len(ps) * 2 // 3])


def group_of(o):
    p = float(o["unit_price"])
    lo, hi = cuts[o["category"]]
    t = 0 if p <= lo else (1 if p <= hi else 2)
    return f'{o["category"]}-T{t + 1}', t


# ---------- 第二步：遍历 5 万行，边算边攒 ----------
prod = defaultdict(lambda: {"rev": 0.0, "qty": 0, "n": 0, "psum": 0.0})
orders_out, reviews_out = [], []

for o in rows:
    pid, t = group_of(o)
    a = amount(o)
    rec = prod[pid]
    rec["qty"] += int(o["quantity"])
    rec["n"] += 1
    rec["psum"] += float(o["unit_price"]) * int(o["quantity"])

    if o["order_status"] in VALID:
        rec["rev"] += a
        refund = a if o["order_status"] == "Returned" else 0.0
        orders_out.append([o["order_id"], pid, o["order_date"],
                           int(o["quantity"]), round(a, 2), round(refund, 2)])

    if o["customer_rating"].strip():
        reviews_out.append([pid, o["order_id"], int(round(float(o["customer_rating"])))])

# ---------- 第三步：补齐商品档案 / 流量 / 广告 ----------
days = 730
products, traffic, ads = [], [], []

for pid in sorted(prod):
    rec = prod[pid]
    cat, tnum = pid.rsplit("-T", 1)
    tier = int(tnum) - 1
    price = round(rec["psum"] / rec["qty"], 2)
    daily = rec["qty"] / days
    lead = random.randint(3, 10)
    stock = round(daily * lead * random.uniform(0.3, 4.0))

    products.append([pid, f"{CN[cat]} {TIER[tier]}", cat, CN[cat], price,
                     round(price * 0.62, 2), stock, round(daily * 3), lead, round(daily, 1)])

    clicks = int(rec["n"] / random.uniform(0.02, 0.05))          # 先有成交，反推点击
    impressions = int(clicks / random.uniform(0.02, 0.06))       # 再有点击，反推曝光
    traffic.append([pid, impressions, clicks])


    spend = round(rec["rev"] * random.uniform(0.05, 0.18), 2)
    ads.append([pid, spend, round(spend * random.uniform(0.9, 4.3), 2)])


# ---------- 第四步：写文件 ----------
def dump(name, header, data):
    with (OUT / name).open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(data)
    print(f"{name}: {len(data)} 行")


dump("products.csv", ["product_id", "name", "category", "category_cn", "price", "cost",
                      "stock", "safety_stock", "lead_time_days", "avg_daily_sales"], products)
dump("orders.csv", ["order_id", "product_id", "order_date", "quantity",
                    "revenue", "refund_amount"], orders_out)
dump("traffic.csv", ["product_id", "impressions", "clicks"], traffic)
dump("ads.csv", ["product_id", "spend", "ad_revenue"], ads)
dump("reviews.csv", ["product_id", "order_id", "rating"], reviews_out)

gmv = round(sum(r["rev"] for r in prod.values()), 2)
refund = round(sum(r[5] for r in orders_out), 2)
print("有效GMV(剔除取消单):", gmv)
print("退货金额:", refund)
print("退货率:", round(refund / gmv * 100, 2), "%")
print("商品组:", len(products))
