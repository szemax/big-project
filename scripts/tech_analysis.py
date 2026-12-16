#!/usr/bin/env python3
"""技术分析数据生成脚本。

从新浪财经取 7 个 A 股宽基指数日线，按固定口径计算：
  量比 = 今日量 / 前 5 日均量（>=1.5 放量，<=0.7 缩量，其余平量）
  MACD 12/26/9（柱 = 2*(DIF-DEA)）
  KDJ 9/3/3
  RSI(14) Wilder 平滑
四指标投票给出五档信号：买入 / 偏多 / 中性 / 偏空 / 卖出
（三个偏多 + 量能中性只记「偏多」，买入留给新金叉/超卖反转等更强形态。）

输出结构与 data/tech.json 一致。仅用标准库。
用法：python3 scripts/tech_analysis.py [--out data/tech.json]
"""
import argparse
import json
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

INDICES = [
    ("上证指数", "000001", "sh000001"),
    ("深证成指", "399001", "sz399001"),
    ("创业板指", "399006", "sz399006"),
    ("科创50", "000688", "sh000688"),
    ("沪深300", "000300", "sh000300"),
    ("中证500", "000905", "sh000905"),
    ("中证1000", "000852", "sh000852"),
]
SINA_URL = ("https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/"
            "CN_MarketData.getKLineData?symbol={symbol}&scale=240&ma=no&datalen=250")


def fetch_daily(symbol):
    req = urllib.request.Request(SINA_URL.format(symbol=symbol),
                                 headers={"User-Agent": "Mozilla/5.0",
                                          "Referer": "https://finance.sina.com.cn/"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        rows = json.loads(resp.read().decode("utf-8"))
    return [{"date": r["day"], "open": float(r["open"]), "high": float(r["high"]),
             "low": float(r["low"]), "close": float(r["close"]),
             "volume": float(r["volume"])} for r in rows]


def ema(values, period):
    k = 2 / (period + 1)
    out = [values[0]]
    for v in values[1:]:
        out.append(v * k + out[-1] * (1 - k))
    return out


def macd(closes):
    fast, slow = ema(closes, 12), ema(closes, 26)
    dif = [f - s for f, s in zip(fast, slow)]
    dea = ema(dif, 9)
    hist = [2 * (d - e) for d, e in zip(dif, dea)]
    return dif, dea, hist


def kdj(rows, n=9):
    k = d = 50.0
    ks, ds, js = [], [], []
    for i, r in enumerate(rows):
        window = rows[max(0, i - n + 1):i + 1]
        lo = min(x["low"] for x in window)
        hi = max(x["high"] for x in window)
        rsv = 50.0 if hi == lo else (r["close"] - lo) / (hi - lo) * 100
        k = 2 / 3 * k + 1 / 3 * rsv
        d = 2 / 3 * d + 1 / 3 * k
        ks.append(k); ds.append(d); js.append(3 * k - 2 * d)
    return ks, ds, js


def rsi(closes, period=14):
    gains, losses = [], []
    for i in range(1, len(closes)):
        diff = closes[i] - closes[i - 1]
        gains.append(max(diff, 0.0))
        losses.append(max(-diff, 0.0))
    if len(gains) < period:
        return 50.0
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    for g, l in zip(gains[period:], losses[period:]):
        avg_gain = (avg_gain * (period - 1) + g) / period
        avg_loss = (avg_loss * (period - 1) + l) / period
    if avg_loss == 0:
        return 100.0
    return 100 - 100 / (1 + avg_gain / avg_loss)


def analyze(name, code, rows):
    closes = [r["close"] for r in rows]
    close, prev = closes[-1], closes[-2]
    change_pct = (close / prev - 1) * 100
    vol_today = rows[-1]["volume"]
    vol_avg5 = sum(r["volume"] for r in rows[-6:-1]) / 5
    vol_ratio = vol_today / vol_avg5 if vol_avg5 else 0.0
    vol_label = "放量" if vol_ratio >= 1.5 else "缩量" if vol_ratio <= 0.7 else "平量"

    dif, dea, hist = macd(closes)
    macd_bull = dif[-1] > dea[-1]
    new_golden = dif[-2] <= dea[-2] and dif[-1] > dea[-1]
    new_death = dif[-2] >= dea[-2] and dif[-1] < dea[-1]
    macd_state = ("新金叉" if new_golden else "新死叉" if new_death
                  else "多头排列" if macd_bull else "空头排列")
    hist_trend = "柱放大" if abs(hist[-1]) > abs(hist[-2]) else "柱收窄"

    ks, ds, js = kdj(rows)
    kdj_bull = ks[-1] > ds[-1]
    kdj_golden = ks[-2] <= ds[-2] and ks[-1] > ds[-1]
    kdj_death = ks[-2] >= ds[-2] and ks[-1] < ds[-1]
    overbought = ks[-1] > 80 and ds[-1] > 80
    oversold = ks[-1] < 20 and ds[-1] < 20
    kdj_state = "K>D" if kdj_bull else "K<D"
    kdj_zone = "超买" if overbought else "超卖" if oversold else None

    r = rsi(closes)
    rsi_zone = ("超买" if r > 70 else "超卖" if r < 30
                else "50上方" if r >= 50 else "50下方")

    # 四指标投票
    score = 0
    score += 1 if macd_bull else -1
    score += 1 if kdj_bull else -1
    score += 1 if 50 <= r <= 70 else -1 if 30 <= r < 50 else 0
    if vol_label == "放量":
        score += 1 if change_pct > 0 else -1
    strong_bull = new_golden or (kdj_golden and oversold) or r < 30
    strong_bear = new_death or (kdj_death and overbought) or r > 70
    if score >= 3 and strong_bull:
        signal = "买入"
    elif score >= 1:
        signal = "偏多"
    elif score == 0:
        signal = "中性"
    elif score <= -3 and strong_bear:
        signal = "卖出"
    else:
        signal = "偏空"

    parts = [f"MACD{'多头' if macd_bull else '空头'}"
             + ("、红柱放大" if macd_bull and hist_trend == "柱放大"
                else "但红柱收窄" if macd_bull else "")]
    parts.append("KDJ走强" if kdj_bull else "KDJ走弱")
    parts.append("RSI站上50" if r >= 50 else "RSI在50下方")
    reason = "，".join(parts) + "。"

    return {
        "name": name, "code": code,
        "close": round(close, 2), "changePct": round(change_pct, 2),
        # 新浪日线 volume 单位为股；亿手 = 股 / 100 / 1e8
        "volumeYiShou": round(vol_today / 1e10, 2),
        "volumeRatio": round(vol_ratio, 2), "volumeLabel": vol_label,
        "macdDif": round(dif[-1], 2), "macdDea": round(dea[-1], 2),
        "macdHist": round(hist[-1], 2), "macdState": macd_state,
        "macdHistTrend": hist_trend,
        "kdjK": round(ks[-1], 2), "kdjD": round(ds[-1], 2),
        "kdjJ": round(js[-1], 2), "kdjState": kdj_state, "kdjZone": kdj_zone,
        "rsi": round(r, 2), "rsiZone": rsi_zone,
        "signal": signal, "score": score, "reason": reason,
        "spark": [round(c, 2) for c in closes[-30:]],
        "_tradeDate": rows[-1]["date"],
    }


def main():
    ap = argparse.ArgumentParser(description="生成 data/tech.json")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent.parent / "data" / "tech.json"))
    args = ap.parse_args()

    indices, trade_date = [], ""
    for name, code, symbol in INDICES:
        rows = fetch_daily(symbol)
        if len(rows) < 120:
            print(f"警告：{name} 仅 {len(rows)} 个交易日数据", file=sys.stderr)
        item = analyze(name, code, rows)
        trade_date = max(trade_date, item.pop("_tradeDate"))
        indices.append(item)
        print(f"{name} {item['close']} {item['changePct']:+.2f}% {item['signal']}")

    up = sum(1 for i in indices if i["changePct"] > 0)
    down = sum(1 for i in indices if i["changePct"] < 0)
    flat = len(indices) - up - down
    counts = {"buy": 0, "bull": 0, "neutral": 0, "bear": 0, "sell": 0}
    key = {"买入": "buy", "偏多": "bull", "中性": "neutral", "偏空": "bear", "卖出": "sell"}
    for i in indices:
        counts[key[i["signal"]]] += 1
    bull_n, bear_n = counts["buy"] + counts["bull"], counts["bear"] + counts["sell"]
    bias = "整体偏多" if bull_n > bear_n else "整体偏空" if bear_n > bull_n else "整体中性"
    headline = f"{up}涨{down}跌" + (f"{flat}平" if flat else "") + f" · {bias}"
    ranked = sorted(indices, key=lambda i: (i["score"], i["rsi"]), reverse=True)

    out = {
        "generatedAt": datetime.now().strftime("%Y-%m-%d"),
        "source": "scripts/tech_analysis.py 生成；原始数据：新浪财经日线",
        "tradeDate": trade_date, "headline": headline, "bias": bias,
        "upCount": up, "downCount": down, "flatCount": flat, "counts": counts,
        "strongestName": ranked[0]["name"], "strongestSignal": ranked[0]["signal"],
        "weakestName": ranked[-1]["name"], "weakestSignal": ranked[-1]["signal"],
        "sourceLabel": "新浪财经日线",
        "fetchedAt": datetime.now(timezone.utc).isoformat(),
        "indices": indices,
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"已写入 {args.out}（交易日 {trade_date}，{headline}）")


if __name__ == "__main__":
    main()
