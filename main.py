from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from agent import make_suggestions
from metrics import build_metrics

app = FastAPI(title="店铺体检 Agent")
STATIC = Path(__file__).parent / "static"


METRICS = build_metrics()                  # 启动时算一次，之后复用


@app.get("/api/summary")
def summary():
    m = METRICS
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
        "margin": round(gross / net * 100, 2),
        "refund_rate": round(refund / gmv * 100, 2),
        "ad_spend": round(sum(x["ad_spend"] for x in m.values()), 2),
        "shop_rating": round(shop_rating, 2),
        "suggestion_count": len(items),
        "total_impact": round(sum(s["impact"] for s in items), 2),
    }


@app.get("/api/products")
def products():
    return sorted(METRICS.values(), key=lambda x: -x["net_revenue"])


@app.get("/api/suggestions")
def suggestions():
    items, _ = make_suggestions(METRICS)
    return items

@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")
