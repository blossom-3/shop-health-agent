import csv
from pathlib import Path

DATA = Path(__file__).parent / "output"


def num(s):
    """把文本转成数字：'12'→12，'12.5'→12.5，转不了就原样返回"""
    try:
        return int(s)
    except ValueError:
        try:
            return float(s)
        except ValueError:
            return s


def _read(fname):
    """读一个 CSV，把所有字段尽量转成数字，返回字典列表"""
    with (DATA / fname).open(encoding="utf-8-sig") as f:
        return [{k: num(v) for k, v in row.items()} for row in csv.DictReader(f)]


def load_products():
    """商品组档案，以 product_id 为键"""
    return {p["product_id"]: p for p in _read("products.csv")}


def load_orders():
    """订单明细，直接返回列表"""
    return _read("orders.csv")


def load_traffic():
    return {t["product_id"]: t for t in _read("traffic.csv")}


def load_ads():
    return {a["product_id"]: a for a in _read("ads.csv")}


def load_reviews():
    return _read("reviews.csv")


def load_tables():
    """一次性读出 5 张表，返回字典，供 metrics 和上传接口共用"""
    return {
        "products": load_products(),
        "orders": load_orders(),
        "traffic": load_traffic(),
        "ads": load_ads(),
        "reviews": load_reviews(),
    }


if __name__ == "__main__":
    products = load_products()
    orders = load_orders()
    print("商品组:", len(products))
    print("订单:", len(orders))
    print("评价:", len(load_reviews()))
    print("第一条订单:", orders[0])
    print("第一个商品组:", list(products.values())[0])
