#!/usr/bin/env python3
"""技术分析数据生成脚本（21 个品种，按相关性分组）。

分组：
  A股宽基（9）：上证指数、深证成指、创业板指、科创50、沪深300、上证50、
                中证500、中证1000、中证2000
  红利策略（2）：中证红利、红利低波
  全球股市（4）：标普500、纳斯达克100、日经225、韩国KOSPI
  贵金属（3）：AU9999（上金所）、XAU（伦敦金）、XAG（伦敦银）
  关注标的（3）：大唐电信（600198）、广电运通（002152）、东方电子（000682）

数据源（均已实测）：
  新浪日线：原 7 个宽基 + 上证50（sh000016）+ 关注标的 3 只个股
    （sh600198、sz002152、sz000682，未复权价，量比照常）。
    注意中证红利 sh000922 新浪数据停在 2019 年，不能用。
  东方财富日线：中证2000（2.932000）、中证红利（1.000922）、
    红利低波（2.H30269；930955 是红利低波100，非同一指数）、标普500（100.SPX）、
    纳斯达克100（100.NDX100）、日经225（100.N225）、韩国KOSPI（100.KS11）、
    AU9999（118.AU9999）、XAU（122.XAU）、XAG（122.XAG）。
    东财接口偶发断连，带重试。

固定口径：
  量比 = 今日量 / 前 5 日均量（>=1.5 放量，<=0.7 缩量，其余平量）；
    无成交量的品种（日经225、XAU、XAG）量比为 null，投票只用其余三指标。
  MACD 12/26/9（柱 = 2*(DIF-DEA)）
  KDJ 9/3/3
  RSI(14) Wilder 平滑
四指标投票给出五档信号：买入 / 偏多 / 中性 / 偏空 / 卖出
（三个偏多 + 量能中性只记「偏多」，买入留给新金叉/超卖反转等更强形态。）

人性面 / 资金面（2026-12-21 新增，专家视角：不信指标，信人性和资金）：
  人性面 = 情绪温度 0-100（一年位置45% + 20日动量35% + 量能热度20%，
    无量品种位置55%+动量45%），分冰点/恐惧/平静/贪婪/狂热；
    附距一年高点回撤、连涨连跌天数、口诀刹车标签（八句口诀量化，未回测）。
  资金面 = 量价资金分 -100..100（当日量价配合40 + 5/20日量能趋势25
    + 20日 OBV 累积35），分资金进场/偏进/观望/偏撤/出逃。
    东财主力净流入接口实测连不上，不用；这是量价推断，不是主力净流入数据。
    无成交量品种（日经/XAU/XAG）资金面为 null，明示看不了。
  顶层 sentimentCapital 以 A股宽基为准给总览结论与背离提醒，
  brakes 汇总全品种触发的口诀刹车。

顶层 headline/counts/strongest/weakest 以 A股宽基组为准（决策横幅口径），
groups 给每组小结，indices 每条带 group/groupLabel/dataDate/unit。
单个品种取数失败时输出占位条目（available=false、signal=null），不中断整批。
仅用标准库。用法：python3 scripts/tech_analysis.py [--out data/tech.json]
"""
import argparse
import json
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

GROUPS = [
    ("a-share", "A股宽基", "大盘方向与风格：大盘 / 成长 / 中小盘"),
    ("dividend", "红利策略", "高股息与低波动，偏防御"),
    ("global", "全球股市", "美股、日股、韩股的风险偏好"),
    ("metals", "贵金属", "避险与通胀预期"),
    ("watchlist", "关注标的", "自选个股，单独盯信号"),
]
GROUP_LABEL = {gid: label for gid, label, _ in GROUPS}

# (名称, 代码, 分组, 数据源, symbol/secid, 单位)
INSTRUMENTS = [
    ("上证指数", "000001", "a-share", "sina", "sh000001", "点"),
    ("深证成指", "399001", "a-share", "sina", "sz399001", "点"),
    ("创业板指", "399006", "a-share", "sina", "sz399006", "点"),
    ("科创50", "000688", "a-share", "sina", "sh000688", "点"),
    ("沪深300", "000300", "a-share", "sina", "sh000300", "点"),
    ("上证50", "000016", "a-share", "sina", "sh000016", "点"),
    ("中证500", "000905", "a-share", "sina", "sh000905", "点"),
    ("中证1000", "000852", "a-share", "sina", "sh000852", "点"),
    ("中证2000", "932000", "a-share", "eastmoney", "2.932000", "点"),
    ("中证红利", "000922", "dividend", "eastmoney", "1.000922", "点"),
    ("红利低波", "H30269", "dividend", "eastmoney", "2.H30269", "点"),
    ("标普500", "SPX", "global", "eastmoney", "100.SPX", "点"),
    ("纳斯达克100", "NDX100", "global", "eastmoney", "100.NDX100", "点"),
    ("日经225", "N225", "global", "eastmoney", "100.N225", "点"),
    ("韩国KOSPI", "KS11", "global", "eastmoney", "100.KS11", "点"),
    ("AU9999", "AU9999", "metals", "eastmoney", "118.AU9999", "元/克"),
    ("XAU 伦敦金", "XAU", "metals", "eastmoney", "122.XAU", "美元/盎司"),
    ("XAG 伦敦银", "XAG", "metals", "eastmoney", "122.XAG", "美元/盎司"),
    ("大唐电信", "600198", "watchlist", "sina", "sh600198", "元"),
    ("广电运通", "002152", "watchlist", "sina", "sz002152", "元"),
    ("东方电子", "000682", "watchlist", "sina", "sz000682", "元"),
]

SINA_URL = ("https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/"
            "CN_MarketData.getKLineData?symbol={symbol}&scale=240&ma=no&datalen=250")
EASTMONEY_URL = ("https://push2his.eastmoney.com/api/qt/stock/kline/get"
                 "?secid={secid}&fields1=f1,f2,f3,f4"
                 "&fields2=f51,f52,f53,f54,f55,f56,f57"
                 "&klt=101&fqt=0&beg=20230101&end=20500101")


def _get(url, referer):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0",
                                               "Referer": referer})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8")


def fetch_sina(symbol):
    rows = json.loads(_get(SINA_URL.format(symbol=symbol),
                           "https://finance.sina.com.cn/"))
    if not rows:
        raise ValueError(f"新浪 {symbol} 返回空")
    # volume 单位为股
    return [{"date": r["day"], "open": float(r["open"]), "high": float(r["high"]),
             "low": float(r["low"]), "close": float(r["close"]),
             "volume": float(r["volume"])} for r in rows]


def fetch_eastmoney(secid, retries=6):
    last_err = None
    for attempt in range(retries):
        try:
            data = json.loads(_get(EASTMONEY_URL.format(secid=secid),
                                   "https://quote.eastmoney.com/"))["data"]
            if not data or not data.get("klines"):
                raise ValueError(f"东方财富 {secid} 返回空")
            rows = []
            for line in data["klines"]:
                # f51日期 f52开 f53收 f54高 f55低 f56量 f57额
                p = line.split(",")
                rows.append({"date": p[0], "open": float(p[1]),
                             "close": float(p[2]), "high": float(p[3]),
                             "low": float(p[4]), "volume": float(p[5])})
            return [r for r in rows if r["close"] > 0][-400:]
        except Exception as err:  # 接口偶发断连，重试
            last_err = err
            if attempt < retries - 1:
                time.sleep(3 * (attempt + 1))  # 退避，接口限流时多等
    raise last_err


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


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def sentiment_capital(rows, change_pct, vol_ratio):
    """人性面（情绪温度）+ 资金面（量价资金分）。口径见文件头，未回测。"""
    closes = [r["close"] for r in rows]
    close = closes[-1]
    window = rows[-250:]
    hi = max(r["high"] for r in window)
    lo = min(r["low"] for r in window)
    pos250 = _clamp((close - lo) / (hi - lo) * 100, 0, 100) if hi > lo else 50.0
    drawdown = (close / hi - 1) * 100
    ret5 = (close / closes[-6] - 1) * 100 if len(closes) > 5 else 0.0
    ret20 = (close / closes[-21] - 1) * 100 if len(closes) > 20 else 0.0
    streak = 0
    for i in range(len(closes) - 1, 0, -1):
        step = closes[i] - closes[i - 1]
        if step == 0 or (streak > 0) != (step > 0) and streak != 0:
            break
        streak += 1 if step > 0 else -1
    rets = [(closes[i] / closes[i - 1] - 1) * 100
            for i in range(max(1, len(closes) - 20), len(closes))]
    mean = sum(rets) / len(rets)
    std20 = (sum((x - mean) ** 2 for x in rets) / len(rets)) ** 0.5 or 1.0
    z = change_pct / std20
    amp = (rows[-1]["high"] - rows[-1]["low"]) / closes[-2] * 100
    amps = [(r["high"] - r["low"]) / closes[i - 1] * 100
            for i, r in enumerate(rows[-21:-1], start=len(rows) - 21)]
    amp_ratio = amp / (sum(amps) / len(amps)) if amps and sum(amps) > 0 else None
    day_range = rows[-1]["high"] - rows[-1]["low"]
    close_pos = ((close - rows[-1]["low"]) / day_range
                 if day_range > 0 else 0.5)

    mom = _clamp(50 + ret20 * 50 / 15, 0, 100)
    if vol_ratio is not None:
        heat = _clamp((vol_ratio - 0.5) / 1.5 * 100, 0, 100)
        temp = 0.45 * pos250 + 0.35 * mom + 0.20 * heat
    else:
        temp = 0.55 * pos250 + 0.45 * mom
    temp = round(_clamp(temp, 0, 100))
    if temp < 20:
        temp_label, temp_note = "冰点", "没人敢买，恐惧到极点。深坑里找机会，但别急着接刀。"
    elif temp < 40:
        temp_label, temp_note = "恐惧", "多数人在观望或割肉，位置偏低。"
    elif temp < 60:
        temp_label, temp_note = "平静", "情绪不极端，看资金往哪走。"
    elif temp < 80:
        temp_label, temp_note = "贪婪", "追涨的人变多，位置偏高，小心别接最后一棒。"
    else:
        temp_label, temp_note = "狂热", "人声鼎沸。卖在人声鼎沸处。"

    brake = None
    if z <= -2 and vol_ratio is not None and vol_ratio >= 1.5:
        brake = "急跌放量 · 立马撤"
    elif z >= 2 and vol_ratio is not None and vol_ratio >= 1.5 and close_pos < 0.4:
        brake = "冲高回落 · 拉高出货"
    elif temp >= 82:
        brake = "人声鼎沸 · 考虑离场"
    elif streak >= 5 and temp >= 70:
        brake = "连续大涨 · 要离场"
    elif z <= -2 and vol_ratio is not None and vol_ratio <= 0.7:
        brake = "急跌无量 · 像洗盘"
    elif drawdown <= -30 and temp <= 35:
        brake = "深坑 · 没人要了"
    elif pos250 >= 95:
        brake = "近一年高位 · 追高危险"

    sentiment = {
        "temp": temp, "label": temp_label, "note": temp_note,
        "pos250": round(pos250, 1), "drawdown250": round(drawdown, 2),
        "ret5": round(ret5, 2), "ret20": round(ret20, 2),
        "streak": streak,
        "ampRatio": round(amp_ratio, 2) if amp_ratio is not None else None,
        "brake": brake,
    }

    vols = [r["volume"] for r in rows]
    if vol_ratio is None or sum(vols[-20:]) <= 0:
        capital = {"score": None, "label": "无量能数据", "pattern": None,
                   "volTrend": None, "obv": None,
                   "note": "无成交量数据，资金面看不了，只看人性位置。"}
        return sentiment, capital

    if vol_ratio >= 1.5:
        pattern, s1 = ("放量上涨", 40) if change_pct > 0 else ("放量下跌", -40)
    elif vol_ratio <= 0.7:
        pattern, s1 = ("缩量上涨 · 惜售", 10) if change_pct > 0 else ("缩量下跌 · 无人接盘", -20)
    else:
        pattern, s1 = ("平量上涨", 15) if change_pct > 0 else ("平量下跌", -15)
    if change_pct == 0:
        pattern, s1 = "平盘", 0
    vol_trend = (sum(vols[-5:]) / 5) / (sum(vols[-20:]) / 20)
    s2 = _clamp((vol_trend - 1) / 0.5, -1, 1) * 25 * (1 if ret5 >= 0 else -1)
    signed = sum((1 if closes[i] > closes[i - 1] else -1 if closes[i] < closes[i - 1] else 0)
                 * vols[i] for i in range(len(rows) - 20, len(rows)))
    obv_ratio = signed / sum(vols[-20:])
    s3 = _clamp(obv_ratio, -1, 1) * 35
    score = round(_clamp(s1 + s2 + s3, -100, 100))
    if score >= 40:
        cap_label, cap_note = "资金进场", "真金白银在买，量价配合。"
    elif score >= 15:
        cap_label, cap_note = "资金偏进", "有资金在悄悄买，还没到抢筹。"
    elif score > -15:
        cap_label, cap_note = "资金观望", "买卖都不积极，等方向。"
    elif score > -40:
        cap_label, cap_note = "资金偏撤", "资金在慢慢撤，别逆着它硬扛。"
    else:
        cap_label, cap_note = "资金出逃", "放量往外跑，先躲开再说。"
    capital = {
        "score": score, "label": cap_label, "pattern": pattern,
        "volTrend": round(vol_trend, 2),
        "obv": "累积" if obv_ratio > 0.1 else "派发" if obv_ratio < -0.1 else "平",
        "note": cap_note,
    }
    return sentiment, capital


def analyze(inst, rows):
    name, code, group, source, _symbol, unit = inst
    closes = [r["close"] for r in rows]
    close, prev = closes[-1], closes[-2]
    change_pct = (close / prev - 1) * 100
    vol_today = rows[-1]["volume"]
    vol_avg5 = sum(r["volume"] for r in rows[-6:-1]) / 5
    if vol_today > 0 and vol_avg5 > 0:
        vol_ratio = vol_today / vol_avg5
        vol_label = "放量" if vol_ratio >= 1.5 else "缩量" if vol_ratio <= 0.7 else "平量"
    else:  # 无成交量品种：量比缺失，投票只用其余三指标
        vol_ratio, vol_label = None, None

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

    # 指标投票（无量品种三指标）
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

    # 成交量亿手仅 A股品种有意义：新浪 volume 为股，东财为手
    if group in ("a-share", "dividend", "watchlist"):
        vol_yi_shou = round(vol_today / 1e10, 2) if source == "sina" \
            else round(vol_today / 1e8, 2)
    else:
        vol_yi_shou = None

    sentiment, capital = sentiment_capital(rows, change_pct, vol_ratio)

    return {
        "name": name, "code": code,
        "group": group, "groupLabel": GROUP_LABEL[group], "unit": unit,
        "available": True, "dataDate": rows[-1]["date"],
        "sentiment": sentiment, "capital": capital,
        "close": round(close, 2), "changePct": round(change_pct, 2),
        "volumeYiShou": vol_yi_shou,
        "volumeRatio": round(vol_ratio, 2) if vol_ratio is not None else None,
        "volumeLabel": vol_label,
        "macdDif": round(dif[-1], 2), "macdDea": round(dea[-1], 2),
        "macdHist": round(hist[-1], 2), "macdState": macd_state,
        "macdHistTrend": hist_trend,
        "kdjK": round(ks[-1], 2), "kdjD": round(ds[-1], 2),
        "kdjJ": round(js[-1], 2), "kdjState": kdj_state, "kdjZone": kdj_zone,
        "rsi": round(r, 2), "rsiZone": rsi_zone,
        "signal": signal, "score": score, "reason": reason,
        "spark": [round(c, 2) for c in closes[-30:]],
    }


def placeholder(inst):
    name, code, group, _source, _symbol, unit = inst
    return {
        "name": name, "code": code,
        "group": group, "groupLabel": GROUP_LABEL[group], "unit": unit,
        "available": False, "dataDate": None,
        "sentiment": None, "capital": None,
        "close": None, "changePct": None, "volumeYiShou": None,
        "volumeRatio": None, "volumeLabel": None,
        "macdDif": None, "macdDea": None, "macdHist": None,
        "macdState": None, "macdHistTrend": None,
        "kdjK": None, "kdjD": None, "kdjJ": None,
        "kdjState": None, "kdjZone": None,
        "rsi": None, "rsiZone": None,
        "signal": None, "score": None,
        "reason": "数据源暂时取不到，下次更新重试。",
        "spark": [],
    }


def summarize(items):
    ok = [i for i in items if i["signal"]]
    up = sum(1 for i in ok if i["changePct"] > 0)
    down = sum(1 for i in ok if i["changePct"] < 0)
    flat = len(ok) - up - down
    counts = {"buy": 0, "bull": 0, "neutral": 0, "bear": 0, "sell": 0}
    key = {"买入": "buy", "偏多": "bull", "中性": "neutral",
           "偏空": "bear", "卖出": "sell"}
    for i in ok:
        counts[key[i["signal"]]] += 1
    bull_n, bear_n = counts["buy"] + counts["bull"], counts["bear"] + counts["sell"]
    bias = "整体偏多" if bull_n > bear_n else "整体偏空" if bear_n > bull_n else "整体中性"
    headline = f"{up}涨{down}跌" + (f"{flat}平" if flat else "") + f" · {bias}"
    ranked = sorted(ok, key=lambda i: (i["score"], i["rsi"]), reverse=True)
    temps = [i["sentiment"]["temp"] for i in ok if i.get("sentiment")]
    caps = [i["capital"]["score"] for i in ok
            if i.get("capital") and i["capital"]["score"] is not None]
    return {
        "avgTemp": round(sum(temps) / len(temps)) if temps else None,
        "avgCapital": round(sum(caps) / len(caps)) if caps else None,
        "headline": headline, "bias": bias,
        "upCount": up, "downCount": down, "flatCount": flat,
        "counts": counts,
        "strongestName": ranked[0]["name"] if ranked else None,
        "strongestSignal": ranked[0]["signal"] if ranked else None,
        "weakestName": ranked[-1]["name"] if ranked else None,
        "weakestSignal": ranked[-1]["signal"] if ranked else None,
    }


def sentiment_capital_overview(indices, core):
    """人性与资金总览：以 A股宽基为准，刹车汇总全品种。"""
    temp, cap = core.get("avgTemp"), core.get("avgCapital")
    if temp is None:
        verdict = "人性与资金数据暂缺。"
    elif temp >= 75:
        verdict = "人性过热，追涨的人太多。顺势也要先想好离场线。"
    elif temp >= 60 and cap is not None and cap < 0:
        verdict = "指标看着热闹，资金却在撤。小心假突破，别追高。"
    elif temp >= 60:
        verdict = "人性偏贪婪，资金还在进。可以顺势，但别接最后一棒。"
    elif temp < 40 and cap is not None and cap > 15:
        verdict = "没人敢买时，资金在悄悄进场。值得盯住。"
    elif temp < 40:
        verdict = "人性偏恐惧，位置不高。深坑里找机会，别急着接刀。"
    elif cap is not None and cap >= 15:
        verdict = "情绪平静，资金偏进。方向偏暖，看强势品种。"
    elif cap is not None and cap <= -15:
        verdict = "情绪平静，资金偏撤。先观望，等资金回来。"
    else:
        verdict = "情绪与资金都平静，没有极端信号。"
    temp_label = ("冰点" if temp is not None and temp < 20 else
                  "恐惧" if temp is not None and temp < 40 else
                  "平静" if temp is not None and temp < 60 else
                  "贪婪" if temp is not None and temp < 80 else
                  "狂热" if temp is not None else None)
    brakes = [{"name": i["name"], "groupLabel": i["groupLabel"],
               "brake": i["sentiment"]["brake"]}
              for i in indices
              if i.get("sentiment") and i["sentiment"]["brake"]]
    covered = sum(1 for i in indices if i.get("sentiment"))
    return {"avgTemp": temp, "tempLabel": temp_label,
            "avgCapital": cap, "verdict": verdict, "brakes": brakes,
            "coverage": f"{covered}/{len(indices)}"}


def main():
    ap = argparse.ArgumentParser(description="生成 data/tech.json")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent.parent / "data" / "tech.json"))
    args = ap.parse_args()

    indices = []
    for inst in INSTRUMENTS:
        name, _code, _group, source, symbol, _unit = inst
        try:
            if source == "eastmoney":
                time.sleep(0.6)  # 东财接口限流，请求间留间隔
            rows = fetch_sina(symbol) if source == "sina" else fetch_eastmoney(symbol)
            if len(rows) < 120:
                print(f"警告：{name} 仅 {len(rows)} 个交易日数据", file=sys.stderr)
            item = analyze(inst, rows)
            print(f"[{item['groupLabel']}] {name} {item['dataDate']} "
                  f"{item['close']} {item['changePct']:+.2f}% {item['signal']}")
        except Exception as err:
            print(f"警告：{name} 取数失败（{err}），输出占位", file=sys.stderr)
            item = placeholder(inst)
        indices.append(item)

    groups = []
    for gid, label, desc in GROUPS:
        members = [i for i in indices if i["group"] == gid]
        groups.append({"id": gid, "label": label, "desc": desc,
                       **summarize(members)})

    # 顶层口径 = A股宽基组（决策横幅 / 首页卡片）
    core = summarize([i for i in indices if i["group"] == "a-share"])
    trade_date = max((i["dataDate"] for i in indices
                      if i["group"] == "a-share" and i["dataDate"]), default="")

    out = {
        "generatedAt": datetime.now().strftime("%Y-%m-%d"),
        "source": "scripts/tech_analysis.py 生成；原始数据：新浪财经 / 东方财富日线",
        "tradeDate": trade_date,
        **core,
        "sourceLabel": "新浪财经 / 东方财富日线",
        "fetchedAt": datetime.now(timezone.utc).isoformat(),
        "groups": groups,
        "indices": indices,
        "sentimentCapital": sentiment_capital_overview(indices, core),
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"已写入 {args.out}（A股交易日 {trade_date}，{core['headline']}，"
          f"共 {len(indices)} 个品种）")


if __name__ == "__main__":
    main()
