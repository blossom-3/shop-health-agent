import csv
import random
from collections import defaultdict
from datetime import date
from pathlib import Path

CN = {"Fashion": "服饰", "Electronics": "数码", "Home & Kitchen": "家居", "Beauty": "美妆",
      "Sports": "运动", "Grocery": "食品", "Books": "图书", "Toys": "玩具",
      "Health": "健康", "Automotive": "汽车用品"}
TIER = ["入门款", "主力款", "高端款"]
VALID = {"Delivered", "Shipped", "Returned"}

REQUIRED = ["order_id", "order_date", "category", "unit_price", "quantity",
            "discount_pct", "order_status", "customer_rating"]

# 列名别名：别人上传的表头常写成中文、带空格、大小写不同，统一映射到标准列名
ALIASES = {
    "order_id":        ["orderid", "id", "订单号", "订单编号", "订单id"],
    "order_date":      ["date", "日期", "下单日期", "订单日期", "下单时间"],
    "category":        ["品类", "类目", "分类", "商品品类"],
    "unit_price":      ["price", "单价", "价格", "商品单价", "售价"],
    "quantity":        ["qty", "数量", "购买数量", "件数"],
    "discount_pct":    ["discount", "折扣", "折扣率", "折扣百分比"],
    "order_status":    ["status", "订单状态", "状态"],
    "customer_rating": ["rating", "评分", "客户评分", "评价分数"],
}

# 状态值别名：只有 Delivered / Shipped / Returned 计入有效订单，Cancelled 剔除
STATUS_ALIASES = {
    "delivered": "Delivered", "shipped": "Shipped", "returned": "Returned",
    "cancelled": "Cancelled", "canceled": "Cancelled",
    "已完成": "Delivered", "已签收": "Delivered", "已发货": "Shipped", "配送中": "Shipped",
    "退货": "Returned", "已退货": "Returned", "退款": "Returned",
    "取消": "Cancelled", "已取消": "Cancelled",
}


def _key(s):
    """比较列名用：去空格、下划线、连字符，统一小写"""
    return (str(s).strip().lower().replace(" ", "").replace("_", "")
            .replace("-", "").replace("\u3000", ""))


def _clean_num(v):
    """去掉数字里的千分位与货币符号"""
    s = str(v).strip()
    for ch in (",", "￥", "¥", "$", "%", " "):
        s = s.replace(ch, "")
    return s


def norm_date(v):
    """把 2024/5/12、2024年5月12日、20240512 统一成 2024-05-12"""
    s = str(v).strip().replace("年", "-").replace("月", "-").replace("日", "")
    s = s.replace("/", "-").replace(".", "-").split(" ")[0].split("T")[0]
    if len(s) == 8 and s.isdigit():
        return f"{s[:4]}-{s[4:6]}-{s[6:]}"
    parts = [p for p in s.split("-") if p]
    if len(parts) == 3 and all(p.isdigit() for p in parts):
        return f"{int(parts[0]):04d}-{int(parts[1]):02d}-{int(parts[2]):02d}"
    return s


def normalize_columns(fieldnames):
    """把上传文件的表头映射成标准列名，返回 (标准列 -> 原列名, 缺失列)"""
    found = {}
    for std in REQUIRED:
        for raw in fieldnames or []:
            if std in found:
                break
            if _key(raw) == _key(std) or _key(raw) in {_key(a) for a in ALIASES.get(std, [])}:
                found[std] = raw
    missing = [c for c in REQUIRED if c not in found]
    return found, missing


def normalize_row(row, found):
    """按映射取列、清洗数字与日期、统一状态值"""
    out = {std: row.get(raw, "") for std, raw in found.items()}
    for k in ("unit_price", "quantity", "discount_pct", "customer_rating"):
        if k in out:
            out[k] = _clean_num(out[k])
    if not str(out.get("discount_pct", "")).strip():
        out["discount_pct"] = "0"
    if "order_date" in out:
        out["order_date"] = norm_date(out["order_date"])
    if "order_status" in out:
        s = str(out["order_status"]).strip()
        out["order_status"] = STATUS_ALIASES.get(_key(s), s.capitalize() if s.isascii() else s)
    return out


def check_columns(fieldnames):
    """检查上传的文件缺了哪些必需列"""
    if not fieldnames:
        return REQUIRED[:]
    return [c for c in REQUIRED if c not in fieldnames]


def amount(o):
    """单笔成交额 = 单价 × 数量 × (1 - 折扣)"""
    return float(o["unit_price"]) * int(o["quantity"]) * (1 - float(o["discount_pct"]) / 100)


def _days_span(orders):
    """按订单日期算出这段时间有几天，用来推日均销量"""
    ds = []
    for o in orders:
        try:
            y, m, d = str(o["order_date"])[:10].split("-")
            ds.append(date(int(y), int(m), int(d)))
        except Exception:
            continue
    if len(ds) < 2:
        return 730
    return max((max(ds) - min(ds)).days + 1, 30)


def build_tables(rows):
    """把原始订单行加工成 5 张表，返回字典，不写文件"""
    random.seed(2026)      # 固定种子：同一份数据每次结果都一样
    rows = [o for o in rows if o.get("category") and o.get("unit_price") and o.get("quantity")]

    # 第一步：每个品类按价格切三档
    prices = defaultdict(set)
    for o in rows:
        prices[o["category"]].add(float(o["unit_price"]))
    cuts = {}
    for cat, ps in prices.items():
        ps = sorted(ps)
        cuts[cat] = (ps[len(ps) // 3], ps[len(ps) * 2 // 3])

    def group_of(o):
        p = float(o["unit_price"])
        lo, hi = cuts[o["category"]]
        t = 0 if p <= lo else (1 if p <= hi else 2)
        return f'{o["category"]}-T{t + 1}', t

    # 第二步：遍历订单，攒商品组和订单明细
    prod = defaultdict(lambda: {"rev": 0.0, "qty": 0, "n": 0, "psum": 0.0})
    orders, reviews = [], []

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
            orders.append({"order_id": o["order_id"], "product_id": pid,
                           "order_date": o["order_date"], "quantity": int(o["quantity"]),
                           "revenue": round(a, 2), "refund_amount": round(refund, 2)})

        if str(o.get("customer_rating", "")).strip():
            reviews.append({"product_id": pid, "order_id": o["order_id"],
                            "rating": int(round(float(o["customer_rating"])))})

    # 第三步：补齐商品档案 / 流量 / 广告
    days = _days_span(orders)
    products, traffic, ads = {}, {}, {}

    for pid in sorted(prod):
        rec = prod[pid]
        if rec["qty"] <= 0:
            continue
        cat, tnum = pid.rsplit("-T", 1)
        tier = int(tnum) - 1
        price = round(rec["psum"] / rec["qty"], 2)
        daily = rec["qty"] / days
        lead = random.randint(3, 10)
        stock = round(daily * lead * random.uniform(0.3, 4.0))
        cn = CN.get(cat, cat)

        products[pid] = {
            "product_id": pid, "name": f"{cn} {TIER[tier]}", "category": cat,
            "category_cn": cn, "price": price, "cost": round(price * 0.62, 2),
            "stock": stock, "safety_stock": round(daily * 3), "lead_time_days": lead,
            "avg_daily_sales": round(daily, 1) or 0.1,
        }

        clicks = max(1, int(rec["n"] / random.uniform(0.02, 0.05)))
        impressions = max(clicks, int(clicks / random.uniform(0.02, 0.06)))
        traffic[pid] = {"product_id": pid, "impressions": impressions, "clicks": clicks}

        spend = round(rec["rev"] * random.uniform(0.05, 0.18), 2)
        ads[pid] = {"product_id": pid, "spend": spend,
                    "ad_revenue": round(spend * random.uniform(0.9, 4.3), 2)}

    return {"products": products, "orders": orders, "traffic": traffic,
            "ads": ads, "reviews": reviews}


if __name__ == "__main__":
    path = Path(__file__).parent / "data" / "ecommerce_orders.csv"
    with path.open(encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing = check_columns(reader.fieldnames)
        rows = list(reader)
    print("缺列:", missing)
    t = build_tables(rows)
    print("商品组:", len(t["products"]))
    print("有效订单:", len(t["orders"]))
    print("有效GMV:", round(sum(o["revenue"] for o in t["orders"]), 2))
    print("退款额:", round(sum(o["refund_amount"] for o in t["orders"]), 2))
