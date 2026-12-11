from metrics import build_metrics


def unit_cost(x):
    """单位成本：净销售额里减掉毛利，剩下的就是成本"""
    sold = x["qty"] or 1
    return (x["net_revenue"] - x["gross_profit"]) / sold


def make_suggestions(m):
    shop_rating = sum(x["rating"] for x in m.values()) / len(m)
    margin = sum(x["gross_profit"] for x in m.values()) / sum(x["net_revenue"] for x in m.values())
    roi_line = 1 / margin
    daily = {pid: (x["stock"] / x["stock_days"] if x["stock_days"] else 0) for pid, x in m.items()}
    unit_margin = {pid: (x["gross_profit"] / x["qty"] if x["qty"] else 0) for pid, x in m.items()}
    out = []

    for pid, x in m.items():
        # 规则 1：可售天数 < 7 天 → 快断货
        if x["stock_days"] < 7:
            gap = 7 - x["stock_days"]
            out.append({
                "product_id": pid, "name": x["name"], "type": "补货",
                "impact": round(daily[pid] * gap * unit_margin[pid], 2),
                "reason": f'可售只剩 {x["stock_days"]} 天，低于 7 天补货期（日均 {daily[pid]:.1f} 件）',
                "action": f'补货 {round(daily[pid] * 14 - x["stock"])} 件',
            })

        # 规则 2：可售天数 > 28 天 → 压货，占着现金
        if x["stock_days"] > 28:
            out.append({
                "product_id": pid, "name": x["name"], "type": "清库存",
                "impact": round(x["stock"] * unit_cost(x) * 0.5, 2),
                "reason": f'库存可售 {x["stock_days"]} 天，超过 28 天警戒线',
                "action": "降价 8% 清仓，目标 45 天内出清一半",
            })

          # 规则 3：广告 ROI 低于盈亏平衡线 → 真金白银在亏
        loss = x["ad_spend"] * (1 - x["ad_roi"] * margin)
        if loss > 0:
            out.append({
                "product_id": pid, "name": x["name"], "type": "砍广告",
                "impact": round(loss, 2),
                "reason": f'广告 ROI {x["ad_roi"]}，低于盈亏平衡线 {roi_line:.2f}（毛利率 {margin * 100:.2f}% 的倒数）',
                "action": "停投或重估投放模型，预算转向自然流量",
            })


        # 规则 4：评分低于全店均值 或 退货率 > 9% → 体验问题
        if x["rating"] < shop_rating - 0.05 or x["refund_rate"] > 9:
            out.append({
                "product_id": pid, "name": x["name"], "type": "体验整改",
                "impact": round(x["refund_amount"] * 0.2, 2),
                "reason": f'评分 {x["rating"]}（全店 {shop_rating:.2f}），退货率 {x["refund_rate"]}%',
                "action": "抽查退货原因，7 天内出整改清单",
            })

    out.sort(key=lambda s: -s["impact"])       # 按影响金额从大到小
    capped, count = [], {}
    for s in out:
        count[s["type"]] = count.get(s["type"], 0) + 1
        if count[s["type"]] <= 5:              # 每类最多 5 条
            capped.append(s)
    return capped, shop_rating



if __name__ == "__main__":
    m = build_metrics()
    items, shop_rating = make_suggestions(m)

    print("全店平均评分:", round(shop_rating, 2))
    print("建议条数:", len(items))
    for t in ["补货", "清库存", "砍广告", "体验整改"]:
        sub = [s for s in items if s["type"] == t]
        print(f"  {t}: {len(sub)} 条，合计影响 {round(sum(s['impact'] for s in sub), 2)}")

    print("\n=== 按影响金额排序，前 8 条 ===")
    for s in items[:8]:
        print(f'{s["impact"]:>10.2f}  [{s["type"]}] {s["name"]} —— {s["reason"]}')

    print("\n总可改善金额:", round(sum(s["impact"] for s in items), 2))
