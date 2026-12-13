
import csv
import io
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response

from agent import make_suggestions
from loader import load_tables
from metrics import build_metrics
from pipeline import build_tables, normalize_columns, normalize_row

app = FastAPI(title="店铺体检 Agent")
STATIC = Path(__file__).parent / "static"
DATA = Path(__file__).parent / "data"

MAX_BYTES = 10 * 1024 * 1024          # 上传上限 10MB
MIN_ROWS = 50                          # 少于 50 行没有分析意义

DEFAULT_TABLES = load_tables()
STATE = {
    "tables": DEFAULT_TABLES,
    "metrics": build_metrics(DEFAULT_TABLES),
    "source": "默认数据集",
    "filename": "",
}


def summarize(m):
    gmv = sum(x["revenue"] for x in m.values())
    refund = sum(x["refund_amount"] for x in m.values())
    net = sum(x["net_revenue"] for x in m.values())
    gross = sum(x["gross_profit"] for x in m.values())
    items, shop_rating = make_suggestions(m)
    return {
        "products": len(m),
        "orders": sum(x["orders"] for x in m.values()),
        "gmv": round(gmv, 2),
        "refund": round(refund, 2),
        "net_revenue": round(net, 2),
        "gross_profit": round(gross, 2),
        "margin": round(gross / net * 100, 2) if net else 0,
        "refund_rate": round(refund / gmv * 100, 2) if gmv else 0,
        "ad_spend": round(sum(x["ad_spend"] for x in m.values()), 2),
        "shop_rating": round(shop_rating, 2),
        "suggestion_count": len(items),
        "total_impact": round(sum(s["impact"] for s in items), 2),
        "source": STATE["source"],
        "filename": STATE["filename"],
    }


@app.get("/api/summary")
def summary():
    return summarize(STATE["metrics"])


def monthly_trend(tables):
    """按月汇总净销售额、退款额与订单数，给趋势折线图用"""
    acc = {}
    for o in tables["orders"]:
        m = str(o["order_date"])[:7]          # 2024-05-12 -> 2024-05
        if len(m) != 7:
            continue
        rec = acc.setdefault(m, {"month": m, "gmv": 0.0, "refund": 0.0, "orders": 0})
        rec["gmv"] += float(o["revenue"])
        rec["refund"] += float(o["refund_amount"])
        rec["orders"] += 1

    out = []
    for _, v in sorted(acc.items()):
        out.append({
            "month": v["month"],
            "net": round(v["gmv"] - v["refund"], 2),
            "refund": round(v["refund"], 2),
            "refund_rate": round(v["refund"] / v["gmv"] * 100, 2) if v["gmv"] else 0,
            "orders": v["orders"],
        })
    return out


def category_summary(metrics):
    """按品类汇总净销售额与毛利率，给品类对比条形图用"""
    acc = {}
    for x in metrics.values():
        rec = acc.setdefault(x["category"], {"category": x["category"], "net": 0.0,
                                             "gross": 0.0, "revenue": 0.0,
                                             "refund": 0.0, "orders": 0})
        rec["net"] += x["net_revenue"]
        rec["gross"] += x["gross_profit"]
        rec["revenue"] += x["revenue"]
        rec["refund"] += x["refund_amount"]
        rec["orders"] += x["orders"]

    out = [{
        "category": v["category"],
        "net_revenue": round(v["net"], 2),
        "gross_profit": round(v["gross"], 2),
        "margin": round(v["gross"] / v["net"] * 100, 2) if v["net"] else 0,
        "refund_rate": round(v["refund"] / v["revenue"] * 100, 2) if v["revenue"] else 0,
        "orders": v["orders"],
    } for v in acc.values()]
    return sorted(out, key=lambda x: -x["margin"])


@app.get("/api/trend")
def trend():
    return monthly_trend(STATE["tables"])


@app.get("/api/category")
def category():
    return category_summary(STATE["metrics"])


@app.get("/api/products")
def products():
    return sorted(STATE["metrics"].values(), key=lambda x: -x["net_revenue"])


@app.get("/api/suggestions")
def suggestions():
    items, _ = make_suggestions(STATE["metrics"])
    return items


@app.post("/api/upload")
async def upload(file: UploadFile = File(...)):
    raw = await file.read()
    if len(raw) > MAX_BYTES:
        raise HTTPException(400, "文件超过 10MB，请先精简后再上传")

    text = None
    for enc in ("utf-8-sig", "utf-8", "gbk"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise HTTPException(400, "文件编码无法识别，请用 Excel 另存为 UTF-8 的 CSV")

    reader = csv.DictReader(io.StringIO(text))
    found, missing = normalize_columns(reader.fieldnames)
    if missing:
        raise HTTPException(400, "缺少必需字段：" + "、".join(missing) + "（支持中文表头，如「订单号」「日期」「单价」）")
    rows = [normalize_row(r, found) for r in reader]
    if len(rows) < MIN_ROWS:
        raise HTTPException(400, f"有效数据只有 {len(rows)} 行，至少需要 {MIN_ROWS} 行")

    try:
        tables = build_tables(rows)
    except Exception as e:
        raise HTTPException(400, f"解析失败：{e}")
    if not tables["products"]:
        raise HTTPException(400, "没有解析出商品组，请检查 category / unit_price / quantity 是否有值")

    STATE["tables"] = tables
    STATE["metrics"] = build_metrics(tables)
    STATE["source"] = "上传数据"
    STATE["filename"] = file.filename or ""
    return {"ok": True, **summarize(STATE["metrics"])}


@app.post("/api/reset")
def reset():
    STATE["tables"] = DEFAULT_TABLES
    STATE["metrics"] = build_metrics(DEFAULT_TABLES)
    STATE["source"] = "默认数据集"
    STATE["filename"] = ""
    return {"ok": True, **summarize(STATE["metrics"])}


@app.get("/api/template")
def template():
    path = DATA / "ecommerce_orders.csv"
    if not path.exists():
        raise HTTPException(404, "模板文件不存在")
    with path.open(encoding="utf-8-sig") as f:
        lines = [f.readline() for _ in range(51)]
    return Response(content="".join(lines), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="sample_orders.csv"'})


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")
