from collections import defaultdict

from loader import load_products, load_orders, load_traffic, load_ads, load_reviews


def build_metrics():
    products = load_products()
    orders = load_orders()
    traffic = load_traffic()
    ads = load_ads()
    reviews = load_reviews()

    rev, refund, qty, cnt = defaultdict(float), defaultdict(float), defaultdict(int), defaultdict(int)
    for o in orders:
        pid = o["product_id"]
        rev[pid] += o["revenue"]
        refund[pid] += o["refund_amount"]
        qty[pid] += o["quantity"]
        cnt[pid] += 1

    ratings = defaultdict(list)
    for r in reviews:
        ratings[r["product_id"]].append(r["rating"])

    result = {}
    for pid, p in products.items():
        revenue = rev[pid]
        refunded = refund[pid]
        net = revenue - refunded                      # 净销售额 = 成交 - 退款
        gross = net - p["cost"] * qty[pid]            # 毛利 = 净销售 - 成本
        t, a = traffic[pid], ads[pid]
        rs = ratings[pid]

        result[pid] = {
            "product_id": pid,
            "name": p["name"],
            "category": p["category_cn"],
            "revenue": round(revenue, 2),
            "refund_amount": round(refunded, 2),
            "net_revenue": round(net, 2),
            "refund_rate": round(refunded / revenue * 100, 2) if revenue else 0,
            "gross_profit": round(gross, 2),
            "margin": round(gross / net * 100, 2) if net else 0,
            "qty": qty[pid],
            "orders": cnt[pid],
            "ctr": round(t["clicks"] / t["impressions"] * 100, 2),
            "cvr": round(cnt[pid] / t["clicks"] * 100, 2),
            "rating": round(sum(rs) / len(rs), 2) if rs else 0,
            "ad_spend": a["spend"],
            "ad_roi": round(a["ad_revenue"] / a["spend"], 2),
            "stock": p["stock"],
            "stock_days": round(p["stock"] / p["avg_daily_sales"], 1),
        }
    return result


if __name__ == "__main__":
    m = build_metrics()

    gmv = sum(x["revenue"] for x in m.values())
    refund = sum(x["refund_amount"] for x in m.values())
    net = sum(x["net_revenue"] for x in m.values())
    gross = sum(x["gross_profit"] for x in m.values())
    spend = sum(x["ad_spend"] for x in m.values())

    print("=== 全店大盘 ===")
    print("销售额:", round(gmv, 2))
    print("退款额:", round(refund, 2))
    print("净销售额:", round(net, 2))
    print("毛利:", round(gross, 2), " 毛利率:", round(gross / net * 100, 2), "%")
    print("退货率:", round(refund / gmv * 100, 2), "%")
    print("广告花费:", round(spend, 2))

    print("\n=== 净销售额前 5 的商品组 ===")
    for x in sorted(m.values(), key=lambda v: -v["net_revenue"])[:5]:
        print(f'{x["name"]:<12} 净销售 {x["net_revenue"]:>10.2f}  退货率 {x["refund_rate"]:>5.2f}%  '
              f'毛利率 {x["margin"]:>6.2f}%  评分 {x["rating"]}')
