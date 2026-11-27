# -*- coding: utf-8 -*-
"""開示にプレミアム／ディスカウントが書かれていないときに、直近の株価を参考値として調べる。

公表日の前営業日の終値と、その日までの1か月・3か月・6か月の終値の単純平均を出す
（TOB の開示が使う「公表日の前営業日を基準日とする」形に合わせる）。
--price を渡すと、それぞれに対するプレミアム（＋）／ディスカウント（−）の率も出す。

株価は Yahoo Finance の日足（無料・鍵なし。非公式のため「参考値」として扱う）。
取得は1回の失敗で1回だけやり直し、取れなければ ok: false を返す（要約・原稿では「株価を取得できず」と言う）。

使い方:
  python quote.py 7203 --date 2026-11-26 --price 4200
    --date : 開示（公表）の日。この日より前の最後の営業日を基準日にする
    --price: TOB 価格・発行価格・自己株TOB 価格など（1株あたり、円）
"""
import argparse
import datetime as dt
import io
import json
import sys
import time

import requests

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

URL = "https://query1.finance.yahoo.com/v8/finance/chart/{sym}"
UA = {"User-Agent": "Mozilla/5.0 (personal disclosure digest)"}
JST = dt.timezone(dt.timedelta(hours=9))


def fetch(code):
    sym = f"{code[:4].upper()}.T"  # TDnet の5桁コード（72030）も4桁にそろえる。194A のような英字入りも可
    last = None
    for i in range(2):
        try:
            r = requests.get(URL.format(sym=sym), params={"range": "1y", "interval": "1d"}, headers=UA, timeout=30)
            r.raise_for_status()
            res = r.json()["chart"]["result"][0]
            ts, closes = res["timestamp"], res["indicators"]["quote"][0]["close"]
            rows = [(dt.datetime.fromtimestamp(t, JST).date(), c) for t, c in zip(ts, closes) if c is not None]
            return sym, rows
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2)
    raise RuntimeError(f"{sym} の株価を取得できず（{type(last).__name__}）")


def months_back(d, n):
    m = d.month - n
    y = d.year + (m - 1) // 12
    m = (m - 1) % 12 + 1
    return d.replace(year=y, month=m, day=min(d.day, 28))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("code")
    ap.add_argument("--date", required=True, help="開示（公表）の日 YYYY-MM-DD")
    ap.add_argument("--price", type=float, help="1株あたりの価格（円）")
    a = ap.parse_args()
    day = dt.date.fromisoformat(a.date)
    out = {"code": a.code, "date": a.date, "source": "Yahoo Finance 日足（参考値）"}
    try:
        sym, rows = fetch(a.code)
    except RuntimeError as e:
        out.update(ok=False, error=str(e))
        print(json.dumps(out, ensure_ascii=False, indent=1))
        return
    prior = [(d, c) for d, c in rows if d < day]
    if not prior:
        out.update(ok=False, error="公表日より前の株価が無い（上場直後など）")
        print(json.dumps(out, ensure_ascii=False, indent=1))
        return
    base_d, base_c = prior[-1]
    out.update(ok=True, symbol=sym, base_date=base_d.isoformat(), close=round(base_c, 1))
    for n in (1, 3, 6):
        since = months_back(base_d, n)
        win = [c for d, c in prior if d > since]
        out[f"avg_{n}m"] = round(sum(win) / len(win), 1) if win else None
    if a.price:
        out["price"] = a.price
        for k in ("close", "avg_1m", "avg_3m", "avg_6m"):
            v = out.get(k)
            if v:
                out[f"premium_vs_{k}_pct"] = round((a.price / v - 1) * 100, 1)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
