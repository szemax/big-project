#!/usr/bin/env python3
"""全市场选股雷达数据生成脚本（沪深A股扫描，错定价候选，非真套利）。

流程：
  1. 东方财富 clist 全市场列表（沪深A股，北交所接口不稳定暂不纳入）：
     f2最新价 f3涨跌幅% f5成交量(手) f6成交额(元) f8换手率% f9市盈率(动态)
     f10量比 f12代码 f13市场(1沪/0深) f14名称 f20总市值 f21流通市值
     f23市净率 f26上市日期(YYYYMMDD) f100行业 f114市盈率(静) f115市盈率(TTM)
     f124行情时间戳。以上字段 2026-12-17 以贵州茅台/平安银行实测核对。
     接口每页上限100条，push2 主站常502，依次试 push2delay / 48.push2。
  2. 东财业绩报表 RPT_LICO_FN_CPD（最新报告期全市场）：
     WEIGHTAVG_ROE 加权ROE%(报告期累计，非年化) YSTZ 营收同比% SJLTZ 净利同比%
     XSMLL 销售毛利率% BASIC_EPS NOTICE_DATE 公告日。
  3. 过滤 ST/停牌(价<=0)/当日涨跌停/上市<60日/成交额<3000万后，
     价值30(PE-TTM、PB 全市场分位) + 质量25(ROE、毛利率) + 成长20(营收/净利增速)
     - 初筛风险扣分，取 Top60。
  4. Top60 取日K（东财前复权优先，失败回退新浪未复权并在数据中标注），
     算13个技术指标、五组投票（每组一票）：趋势 MA/MACD/JS/GDX、
     震荡 KDJ/RSI/WR/UOS、通道 MIKE/XS/GDX、量价 VOL/OBV、波动 ATR(不投票)。
     GDX(鬼道线)无可靠通行公式，v1 标注未实现、不参与投票，不给假信号。
     XS 用大智慧通行版公式；MIKE 用 TYP=(H+L+C)/3、N=12 通行版。
     技术分 = 四个投票组得分映射到 0-15。
  5. CAPM：沪深300(1.000300)为市场组合，近250日日收益（按日期对齐）回归
     Ri-Rf/252 = Alpha + Beta*(Rm-Rf/252)，Alpha 年化 = 日Alpha*252，
     年化波动 = 日收益标准差*sqrt(252)。Rf=2%、市场风险溢价=5% 为标注假设值，
     E(R)=Rf+Beta*5%。高Beta风险扣分：Beta>1.5 扣2、>1.2 扣1（ATR只提示不扣分，
     避免与波动重复扣分）。
  6. 资产负债率：东财 MAINFINADATA 最新报告期 ZCFZL（金融行业不扣分）。
  7. DDM：东财分红 RPT_SHAREBONUS_DET 已实施分配，近12个月每股股息 D0；
     近3个完整自然年均有分红且最低/最高>=0.4 才算稳定分红，
     V=D0*(1+g)/(r-g)，r=CAPM期望收益，g 取 0%/2%/4% 三档敏感性。
  8. 组合层：Top20 等权组合 Beta/年化波动/与沪深300相关性（日收益协方差实算）、
     行业集中度、逆波动风险平价参考权重（单只上限15%）。
仅用标准库。用法：python3 scripts/stock_radar.py [--out data/stocks.json]
"""
import argparse
import json
import math
import statistics
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path

RF = 0.02            # 无风险利率假设值（标注假设，非实测）
MARKET_PREMIUM = 0.05  # 市场风险溢价假设值（标注假设）
CLIST_HOSTS = ["push2delay.eastmoney.com", "48.push2.eastmoney.com",
               "push2.eastmoney.com"]
CLIST_FIELDS = ("f2,f3,f5,f6,f8,f9,f10,f12,f13,f14,f20,f21,f23,f26,"
                "f100,f114,f115,f124")
CLIST_FS = "m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23"  # 沪深A股（不含北交所）
FINANCIAL_INDUSTRIES = ("银行", "保险", "证券", "多元金融", "信托", "期货")


def _get_json(url, referer="https://quote.eastmoney.com/", retries=5):
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": "Mozilla/5.0", "Referer": referer})
            with urllib.request.urlopen(req, timeout=25) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as err:
            last = err
            if i < retries - 1:
                time.sleep(3 * (i + 1))
    raise last


def num(v):
    try:
        if v is None or v == "-":
            return None
        return float(v)
    except (TypeError, ValueError):
        return None


# ---------------- 全市场列表 ----------------
def _clist_page(page):
    for host in CLIST_HOSTS:
        # fid=f12 按代码排序，分页稳定不重不漏
        url = (f"https://{host}/api/qt/clist/get?pn={page}&pz=100&po=0&np=1"
               f"&fltt=2&invt=2&fid=f12&fs={CLIST_FS}&fields={CLIST_FIELDS}")
        try:
            return _get_json(url, retries=1)["data"]
        except Exception as err:
            print(f"警告：clist {host} 第{page}页失败（{err}）", file=sys.stderr)
    return None


def fetch_clist():
    from concurrent.futures import ThreadPoolExecutor
    first = _clist_page(1)
    if not first:
        print("东财 clist 不可用，回退新浪全市场列表", file=sys.stderr)
        return fetch_sina_list()
    total = first["total"]
    pages = {1: first["diff"]}
    # 带页码的并发拉取（失败轮次重试）
    todo = [p for p in range(2, math.ceil(total / 100) + 1) if p not in pages]
    for round_ in range(8):
        if not todo:
            break
        with ThreadPoolExecutor(4) as ex:
            results = dict(zip(todo, ex.map(_clist_page, todo)))
        todo = []
        for page, data in results.items():
            if data and data.get("diff"):
                pages[page] = data["diff"]
            else:
                todo.append(page)
        if todo:
            print(f"clist 还有 {len(todo)} 页待重试：{todo[:10]}", file=sys.stderr)
            time.sleep(8)
    if todo:
        raise RuntimeError(f"clist 以下页始终失败：{todo}")
    rows = [r for p in sorted(pages) for r in pages[p]]
    # 按代码去重（分页期间行情变动可能重复）
    seen, out = set(), []
    for r in rows:
        if r["f12"] not in seen:
            seen.add(r["f12"])
            out.append(r)
    return out, total, "东方财富全市场列表（PE为TTM口径）"


def fetch_sina_list():
    """新浪 hs_a 全市场列表回退：per为市盈率、pb市净率、mktcap总市值(万元)、
    turnoverratio换手率%。无行业/上市日期：行业由业绩报表BOARD_NAME补，
    上市不足60日改在候选日K长度上核查。北交所(bj)剔除以保持沪深口径。"""
    from concurrent.futures import ThreadPoolExecutor
    def page(p):
        url = ("https://vip.stock.finance.sina.com.cn/quotes_service/api/"
               "json_v2.php/Market_Center.getHQNodeData"
               f"?page={p}&num=100&sort=symbol&asc=1&node=hs_a&symbol=&_s_r_a=page")
        return _get_json(url, referer="https://finance.sina.com.cn/", retries=4)
    count = _get_json("https://vip.stock.finance.sina.com.cn/quotes_service/api/"
                      "json_v2.php/Market_Center.getHQNodeStockCount?node=hs_a",
                      referer="https://finance.sina.com.cn/", retries=4)
    total_all = int(count)
    with ThreadPoolExecutor(6) as ex:
        pages = list(ex.map(page, range(1, math.ceil(total_all / 100) + 1)))
    rows = []
    for pg in pages:
        for r in pg:
            sym = r["symbol"]
            if not sym.startswith(("sh", "sz")):
                continue
            rows.append({
                "f2": num(r["trade"]), "f3": num(r["changepercent"]),
                "f6": num(r["amount"]), "f8": num(r["turnoverratio"]),
                "f12": r["code"], "f13": 1 if sym.startswith("sh") else 0,
                "f14": r["name"], "f20": (num(r["mktcap"]) or 0) * 1e4,
                "f23": num(r["pb"]), "f26": None, "f100": None,
                "f115": num(r["per"]), "f124": None})
    return rows, len(rows), "新浪全市场列表回退（东财clist失败；PE为新浪市盈率口径）"


# ---------------- 财务（业绩报表 + 负债率 + 分红） ----------------
def datacenter(report, filt, sort_col, sort_type, page_size=500, page=1,
               columns="ALL"):
    q = urllib.parse.urlencode({
        "reportName": report, "columns": columns, "filter": filt,
        "pageNumber": page, "pageSize": page_size,
        "sortColumns": sort_col, "sortTypes": sort_type,
        "source": "WEB", "client": "WEB"})
    d = _get_json(f"https://datacenter-web.eastmoney.com/api/data/v1/get?{q}",
                  referer="https://data.eastmoney.com/")
    return (d.get("result") or {})


def fetch_financials():
    """最新报告期全市场业绩报表，返回 (dict code->row, 报告期, 报告名)。"""
    head = datacenter("RPT_LICO_FN_CPD", "", "REPORTDATE", -1, page_size=1)
    latest = head["data"][0]
    report_date = latest["REPORTDATE"][:10]
    rows, page = [], 1
    while True:
        res = datacenter("RPT_LICO_FN_CPD", f"(REPORTDATE='{report_date}')",
                         "SECURITY_CODE", 1, page_size=500, page=page)
        rows.extend(res.get("data") or [])
        if page >= (res.get("pages") or 1):
            break
        page += 1
        time.sleep(0.4)
    return {r["SECURITY_CODE"]: r for r in rows}, report_date, latest.get("DATATYPE")


def fetch_debt_ratio(codes_with_suffix, report_date):
    """MAINFINADATA 最新报告期资产负债率 ZCFZL，批量 in 查询。"""
    out = {}
    for i in range(0, len(codes_with_suffix), 30):
        chunk = codes_with_suffix[i:i + 30]
        in_list = ",".join(f'"{c}"' for c in chunk)
        filt = f'(SECUCODE in ({in_list}))(REPORT_DATE=\'{report_date}\')'
        try:
            res = datacenter("RPT_F10_FINANCE_MAINFINADATA", filt,
                             "SECURITY_CODE", 1, page_size=30,
                             columns="SECUCODE,SECURITY_CODE,REPORT_DATE,ZCFZL")
            for r in res.get("data") or []:
                out[r["SECURITY_CODE"]] = num(r.get("ZCFZL"))
        except Exception as err:
            print(f"警告：负债率批量查询失败（{err}）", file=sys.stderr)
        time.sleep(0.4)
    return out


def fetch_dividends(code):
    """已实施分红历史：[(除息日date, 每股股息元)]。PRETAX_BONUS_RMB 为每10股。"""
    try:
        res = datacenter("RPT_SHAREBONUS_DET", f'(SECURITY_CODE="{code}")',
                         "REPORT_DATE", -1, page_size=40)
    except Exception as err:
        print(f"警告：{code} 分红查询失败（{err}）", file=sys.stderr)
        return None
    out = []
    for r in res.get("data") or []:
        bonus, ex = num(r.get("PRETAX_BONUS_RMB")), r.get("EX_DIVIDEND_DATE")
        if bonus and bonus > 0 and ex and "实施" in (r.get("ASSIGN_PROGRESS") or ""):
            out.append((date.fromisoformat(ex[:10]), bonus / 10.0))
    return out


# ---------------- 日K ----------------
_em_kline_dead = False


def fetch_kline(code, market):
    """返回 (rows, source)。东财前复权优先，失败回退新浪未复权。"""
    global _em_kline_dead
    secid = f"{market}.{code}"
    if not _em_kline_dead:
        url = ("https://push2his.eastmoney.com/api/qt/stock/kline/get"
               f"?secid={secid}&fields1=f1,f2,f3"
               "&fields2=f51,f52,f53,f54,f55,f56,f57"
               "&klt=101&fqt=1&beg=20240101&end=20500101")
        try:
            data = _get_json(url, retries=2)["data"]
            rows = []
            for line in data["klines"]:
                p = line.split(",")  # 日期 开 收 高 低 量(手) 额
                rows.append({"date": p[0], "open": float(p[1]),
                             "close": float(p[2]), "high": float(p[3]),
                             "low": float(p[4]), "volume": float(p[5])})
            rows = [r for r in rows if r["close"] > 0][-400:]
            if len(rows) >= 60:
                return rows, "东方财富前复权日线"
            raise ValueError("日K不足60根")
        except Exception as err:
            print(f"警告：东财日K {secid} 失败（{err}），回退新浪", file=sys.stderr)
            _em_kline_dead = True  # 主机整体不可用时不再逐只重试
    symbol = ("sh" if market == 1 else "sz") + code
    url = ("https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/"
           f"CN_MarketData.getKLineData?symbol={symbol}&scale=240&ma=no&datalen=400")
    raw = _get_json(url, referer="https://finance.sina.com.cn/", retries=4)
    rows = [{"date": r["day"], "open": float(r["open"]), "high": float(r["high"]),
             "low": float(r["low"]), "close": float(r["close"]),
             "volume": float(r["volume"])} for r in raw if float(r["close"]) > 0]
    if len(rows) < 60:
        raise ValueError(f"{symbol} 日K不足60根")
    return rows, "新浪未复权日线（东财接口失败回退）"


# ---------------- 技术指标 ----------------
def sma(values, n):
    return sum(values[-n:]) / n if len(values) >= n else None


def ema_series(values, period):
    k = 2 / (period + 1)
    out = [values[0]]
    for v in values[1:]:
        out.append(v * k + out[-1] * (1 - k))
    return out


def vote_of(signals):
    """组内多数决：返回 1偏多 / -1偏空 / 0中性。"""
    s = sum(signals)
    return 1 if s > 0 else -1 if s < 0 else 0


def technical(rows):
    closes = [r["close"] for r in rows]
    highs = [r["high"] for r in rows]
    lows = [r["low"] for r in rows]
    vols = [r["volume"] for r in rows]
    c = closes[-1]
    ind = {}

    # 趋势组：MA / MACD / JS / GDX(未实现)
    ma5, ma20, ma60 = sma(closes, 5), sma(closes, 20), sma(closes, 60)
    ind["MA"] = {"value": round(ma20, 2), "signal": vote_of(
        [1 if c > ma20 else -1, 1 if ma5 > ma20 else -1,
         1 if ma20 > ma60 else -1]),
        "note": f"价{'>' if c > ma20 else '<'}MA20，MA5{'>' if ma5 > ma20 else '<'}MA20"}
    dif = [f - s for f, s in zip(ema_series(closes, 12), ema_series(closes, 26))]
    dea = ema_series(dif, 9)
    ind["MACD"] = {"value": round(dif[-1] - dea[-1], 3),
                   "signal": 1 if dif[-1] > dea[-1] else -1,
                   "note": "DIF>DEA多头" if dif[-1] > dea[-1] else "DIF<DEA空头"}
    js_series = [100 * (closes[i] - closes[i - 5]) / (5 * closes[i - 5])
                 for i in range(5, len(closes))]
    js, majs = js_series[-1], sma(js_series, 5)
    ind["JS"] = {"value": round(js, 3), "signal": 1 if js > majs else -1,
                 "note": "加速线在均线上方" if js > majs else "加速线在均线下方"}
    ind["GDX"] = {"value": None, "signal": None,
                  "note": "未实现：鬼道线无可靠通行公式，v1不投票"}

    # 震荡组：KDJ / RSI / WR / UOS
    k = d = 50.0
    for i, r in enumerate(rows):
        w = rows[max(0, i - 8):i + 1]
        lo, hi = min(x["low"] for x in w), max(x["high"] for x in w)
        rsv = 50.0 if hi == lo else (r["close"] - lo) / (hi - lo) * 100
        k = 2 / 3 * k + 1 / 3 * rsv
        d = 2 / 3 * d + 1 / 3 * k
    ind["KDJ"] = {"value": round(k, 1),
                  "signal": 0 if k > 85 or k < 15 else (1 if k > d else -1),
                  "note": f"K{round(k)} D{round(d)}" +
                          (" 超买" if k > 85 else " 超卖" if k < 15 else "")}
    gains = [max(closes[i] - closes[i - 1], 0) for i in range(1, len(closes))]
    losses = [max(closes[i - 1] - closes[i], 0) for i in range(1, len(closes))]
    ag, al = sum(gains[:14]) / 14, sum(losses[:14]) / 14
    for g, l in zip(gains[14:], losses[14:]):
        ag, al = (ag * 13 + g) / 14, (al * 13 + l) / 14
    rsi = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    ind["RSI"] = {"value": round(rsi, 1),
                  "signal": 1 if 50 <= rsi <= 70 else -1 if 30 <= rsi < 50 else 0,
                  "note": "超买" if rsi > 70 else "超卖" if rsi < 30
                          else "50上方" if rsi >= 50 else "50下方"}
    hh, ll = max(highs[-14:]), min(lows[-14:])
    wr = -100.0 if hh == ll else (hh - c) / (hh - ll) * -100
    ind["WR"] = {"value": round(wr, 1),
                 "signal": 1 if -50 <= wr <= -20 else -1 if -80 <= wr < -50 else 0,
                 "note": "超买区" if wr > -20 else "超卖区" if wr < -80 else "中性区"}
    def acc(n):
        num_ = den = 0.0
        for i in range(len(rows) - n, len(rows)):
            th = max(rows[i]["high"], rows[i - 1]["close"])
            tl = min(rows[i]["low"], rows[i - 1]["close"])
            num_ += rows[i]["close"] - tl
            den += th - tl
        return num_ / den if den else 0.5
    uos = (acc(7) * 4 + acc(14) * 2 + acc(28)) / 7 * 100
    ind["UOS"] = {"value": round(uos, 1),
                  "signal": 1 if 50 <= uos <= 70 else -1 if 30 <= uos < 50 else 0,
                  "note": "终极波动，50上方偏强" if uos >= 50 else "终极波动，50下方偏弱"}

    # 通道组：MIKE / XS / GDX(未实现)
    typ = (highs[-1] + lows[-1] + c) / 3
    hn, ln = max(highs[-12:]), min(lows[-12:])
    mike_wr, mike_ws = typ + (typ - ln), typ - (hn - typ)
    ind["MIKE"] = {"value": round(typ, 2),
                   "signal": -1 if c >= mike_wr else 1 if c <= mike_ws else
                             (1 if c > typ else -1),
                   "note": f"初级压力{round(mike_wr, 2)} 支撑{round(mike_ws, 2)}"}
    vwap = []
    for n in (4, 6, 13, 24):
        cv = sum(closes[i] * vols[i] for i in range(len(closes) - n, len(closes)))
        vv = sum(vols[i] for i in range(len(vols) - n, len(vols)))
        vwap.append(cv / vv if vv else c)
    xs_mid = sum(vwap) / 4
    xs_up, xs_dn = xs_mid * 1.06, xs_mid * 0.94
    ind["XS"] = {"value": round(xs_mid, 2),
                 "signal": -1 if c >= xs_up else 1 if c <= xs_dn else
                           (1 if c > xs_mid else -1),
                 "note": f"薛斯小通道 {round(xs_dn, 2)}–{round(xs_up, 2)}"}

    # 量价组：VOL量比 / OBV
    vol_ratio = vols[-1] / (sum(vols[-6:-1]) / 5) if sum(vols[-6:-1]) else None
    chg = closes[-1] / closes[-2] - 1
    ind["VOL"] = {"value": round(vol_ratio, 2) if vol_ratio else None,
                  "signal": (1 if chg > 0 else -1) if vol_ratio and vol_ratio >= 1.5
                            else 0,
                  "note": f"量比{round(vol_ratio, 2)}" if vol_ratio else "量比缺失"}
    obv = [0.0]
    for i in range(1, len(closes)):
        obv.append(obv[-1] + (vols[i] if closes[i] > closes[i - 1]
                              else -vols[i] if closes[i] < closes[i - 1] else 0))
    ind["OBV"] = {"value": None,
                  "signal": 1 if obv[-1] > sma(obv, 20) else -1,
                  "note": "OBV在20日均线上方" if obv[-1] > sma(obv, 20)
                          else "OBV在20日均线下方"}

    # 波动组：ATR(14) 只提示
    trs = [max(rows[i]["high"] - rows[i]["low"],
               abs(rows[i]["high"] - rows[i - 1]["close"]),
               abs(rows[i]["low"] - rows[i - 1]["close"]))
           for i in range(1, len(rows))]
    atr = trs[0]
    for tr in trs[1:]:
        atr = (atr * 13 + tr) / 14
    ind["ATR"] = {"value": round(atr, 3), "signal": None,
                  "note": f"ATR占股价{round(atr / c * 100, 2)}%，止损参考约2×ATR"}

    groups = {
        "趋势": ["MA", "MACD", "JS", "GDX"],
        "震荡": ["KDJ", "RSI", "WR", "UOS"],
        "通道": ["MIKE", "XS", "GDX"],
        "量价": ["VOL", "OBV"],
        "波动": ["ATR"],
    }
    group_votes = {}
    for g, names in groups.items():
        sigs = [ind[n]["signal"] for n in names if ind[n]["signal"] is not None]
        group_votes[g] = vote_of(sigs) if sigs else None
    voting = [group_votes[g] for g in ("趋势", "震荡", "通道", "量价")]
    tech_score = round((sum(voting) + 4) / 8 * 15, 1)  # -4..+4 映射 0..15
    return {"indicators": ind, "groupVotes": group_votes,
            "techScore": tech_score, "atrPct": round(atr / c * 100, 2),
            "klineDate": rows[-1]["date"]}


# ---------------- CAPM / 组合 ----------------
def daily_returns(rows):
    return {rows[i]["date"]: rows[i]["close"] / rows[i - 1]["close"] - 1
            for i in range(1, len(rows))}


def capm(stock_ret, market_ret):
    dates = sorted(set(stock_ret) & set(market_ret))[-250:]
    if len(dates) < 60:
        return None
    rf_d = RF / 252
    xs = [market_ret[d] - rf_d for d in dates]
    ys = [stock_ret[d] - rf_d for d in dates]
    mx, my = statistics.mean(xs), statistics.mean(ys)
    var = sum((x - mx) ** 2 for x in xs)
    beta = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / var if var else None
    if beta is None:
        return None
    alpha_d = my - beta * mx
    vol = statistics.pstdev([stock_ret[d] for d in dates]) * math.sqrt(252)
    return {"beta": round(beta, 3), "alphaAnnualPct": round(alpha_d * 252 * 100, 2),
            "volAnnualPct": round(vol * 100, 2), "windowDays": len(dates),
            "expectedReturnPct": round((RF + beta * MARKET_PREMIUM) * 100, 2)}


def portfolio(cands, returns_by_code, market_ret):
    codes = [c["code"] for c in cands]
    common = set(market_ret)
    for code in codes:
        common &= set(returns_by_code[code])
    dates = sorted(common)[-250:]
    port_ret = [sum(returns_by_code[code][d] for code in codes) / len(codes)
                for d in dates]
    mkt = [market_ret[d] for d in dates]
    mp, mm = statistics.mean(port_ret), statistics.mean(mkt)
    cov = sum((a - mp) * (b - mm) for a, b in zip(port_ret, mkt))
    var_m = sum((b - mm) ** 2 for b in mkt)
    var_p = sum((a - mp) ** 2 for a in port_ret)
    beta = cov / var_m if var_m else None
    corr = cov / math.sqrt(var_p * var_m) if var_p and var_m else None
    industries = {}
    for c in cands:
        industries[c["industry"] or "未知"] = industries.get(c["industry"] or "未知", 0) + 1
    top_ind = max(industries.items(), key=lambda x: x[1])
    # 逆波动权重，单只上限15%迭代截断
    inv = {c["code"]: 1 / c["capm"]["volAnnualPct"] if c.get("capm") else 0
           for c in cands}
    weights = {k: v / sum(inv.values()) for k, v in inv.items()}
    for _ in range(20):
        over = {k: w - 0.15 for k, w in weights.items() if w > 0.15}
        if not over:
            break
        excess = sum(over.values())
        under = [k for k, w in weights.items() if w < 0.15]
        for k in over:
            weights[k] = 0.15
        for k in under:
            weights[k] += excess / len(under)
    return {
        "equalWeightBeta": round(beta, 3) if beta is not None else None,
        "equalWeightVolAnnualPct": round(statistics.pstdev(port_ret) * math.sqrt(252) * 100, 2),
        "corrWithHs300": round(corr, 3) if corr is not None else None,
        "windowDays": len(dates),
        "industryCount": len(industries),
        "topIndustry": {"name": top_ind[0], "count": top_ind[1],
                        "sharePct": round(top_ind[1] / len(cands) * 100, 1)},
        "riskParityWeights": [{"code": c["code"], "name": c["name"],
                               "weightPct": round(weights[c["code"]] * 100, 1)}
                              for c in cands],
        "note": "等权组合与逆波动权重仅为风险分散参考，未回测，非投资建议。",
    }


# ---------------- 评分 ----------------
def percentile_rank(sorted_vals, v):
    lo, hi = 0, len(sorted_vals)
    while lo < hi:
        mid = (lo + hi) // 2
        if sorted_vals[mid] < v:
            lo = mid + 1
        else:
            hi = mid
    return lo / len(sorted_vals) if sorted_vals else 0.5


def clamp_score(v, lo, hi, full):
    if v is None:
        return 0.0
    return round(max(0.0, min(1.0, (v - lo) / (hi - lo))) * full, 1)


def limit_pct(code):
    if code.startswith(("688", "300", "301")):
        return 20.0
    return 10.0


def main():
    ap = argparse.ArgumentParser(description="生成 data/stocks.json")
    ap.add_argument("--out", default=str(
        Path(__file__).resolve().parent.parent / "data" / "stocks.json"))
    args = ap.parse_args()
    today = datetime.now(ZoneInfo('Asia/Shanghai')).date()

    print("拉取全市场列表…")
    raw, total, list_source = fetch_clist()
    print(f"全市场 {total} 只，去重后 {len(raw)} 只")
    print("拉取最新报告期财务…")
    fin, report_date, report_name = fetch_financials()
    print(f"财务报告期 {report_date}（{report_name}），{len(fin)} 条")

    excluded = {"ST": 0, "停牌或无价": 0, "涨跌停": 0, "上市不足60日": 0,
                "成交额过低": 0}
    pool = []
    for r in raw:
        name, code = r["f14"], r["f12"]
        price, pct, amount = num(r["f2"]), num(r["f3"]), num(r["f6"])
        if "ST" in name.upper():
            excluded["ST"] += 1
            continue
        if not price or price <= 0 or not amount:
            excluded["停牌或无价"] += 1
            continue
        if pct is not None and abs(pct) >= limit_pct(code) - 0.15:
            excluded["涨跌停"] += 1
            continue
        listed = str(r.get("f26") or "")
        if len(listed) == 8:
            try:
                if (today - date(int(listed[:4]), int(listed[4:6]),
                                 int(listed[6:]))).days < 60:
                    excluded["上市不足60日"] += 1
                    continue
            except ValueError:
                pass
        if amount < 30_000_000:
            excluded["成交额过低"] += 1
            continue
        pool.append(r)
    print(f"过滤后股票池 {len(pool)} 只，剔除 {excluded}")

    pe_vals = sorted(v for v in (num(r["f115"]) for r in pool) if v and v > 0)
    pb_vals = sorted(v for v in (num(r["f23"]) for r in pool) if v and v > 0)

    scored = []
    for r in pool:
        code = r["f12"]
        f = fin.get(code, {})
        pe, pb = num(r["f115"]), num(r["f23"])
        roe, gross = num(f.get("WEIGHTAVG_ROE")), num(f.get("XSMLL"))
        rev_g, profit_g = num(f.get("YSTZ")), num(f.get("SJLTZ"))
        missing = [k for k, v in [("PE-TTM", pe), ("PB", pb), ("ROE", roe),
                                  ("毛利率", gross), ("营收增速", rev_g),
                                  ("净利增速", profit_g)] if v is None]
        value = round((15 * (1 - percentile_rank(pe_vals, pe)) if pe and pe > 0 else 0)
                      + (15 * (1 - percentile_rank(pb_vals, pb)) if pb and pb > 0 else 0), 1)
        quality = round(clamp_score(roe, 0, 15, 15) + clamp_score(gross, 0, 50, 10), 1)
        growth = round(clamp_score(rev_g, -20, 40, 10)
                       + clamp_score(profit_g, -30, 60, 10), 1)
        risk, risk_notes = 0.0, []
        turnover, pct = num(r["f8"]), num(r["f3"])
        if turnover and turnover > 15:
            risk += 3; risk_notes.append(f"换手率{turnover}%过高，投机性强")
        elif turnover and turnover > 10:
            risk += 2; risk_notes.append(f"换手率{turnover}%偏高")
        if pct and pct > 7:
            risk += 2; risk_notes.append(f"今日已涨{pct}%，追高风险")
        if pe is not None and pe <= 0:
            risk += 3; risk_notes.append("PE为负，盈利为负或异常")
        if profit_g is not None and profit_g < -30:
            risk += 3; risk_notes.append(f"净利同比{round(profit_g, 1)}%，业绩下滑")
        if roe is not None and roe < 0:
            risk += 3; risk_notes.append(f"ROE为负（{roe}%）")
        scored.append({
            "code": code, "name": r["f14"], "market": int(r["f13"]),
            "industry": r.get("f100") or f.get("BOARD_NAME"), "price": num(r["f2"]),
            "changePct": pct, "amountYi": round(num(r["f6"]) / 1e8, 2),
            "turnoverPct": turnover, "peTtm": pe, "pb": pb,
            "marketCapYi": round(num(r["f20"]) / 1e8) if num(r["f20"]) else None,
            "roe": roe, "grossMargin": gross, "revGrowth": rev_g,
            "profitGrowth": profit_g, "eps": num(f.get("BASIC_EPS")),
            "missing": missing,
            "scores": {"value": value, "quality": quality, "growth": growth},
            "riskDeduction": risk, "riskNotes": risk_notes,
            "preScore": round(value + quality + growth - risk, 1),
            "quoteTs": r.get("f124"),
        })
    scored.sort(key=lambda x: x["preScore"], reverse=True)
    top60 = scored[:60]
    print(f"初筛 Top60，最低初筛分 {top60[-1]['preScore']}")

    # 沪深300市场组合
    mkt_rows, mkt_source = fetch_kline("000300", 1)
    market_ret = daily_returns(mkt_rows)

    # 负债率（Top60批量）
    suffix = {c["code"]: c["code"] + (".SH" if c["market"] == 1 else ".SZ")
              for c in top60}
    debt = fetch_debt_ratio(list(suffix.values()), report_date)

    returns_by_code, kline_sources = {}, set()
    for c in top60:
        try:
            rows, src = fetch_kline(c["code"], c["market"])
        except Exception as err:
            print(f"警告：{c['code']} {c['name']} 日K失败（{err}）", file=sys.stderr)
            c["tech"] = None
            c["capm"] = None
            continue
        kline_sources.add(src)
        c["klineSource"] = src
        c["tech"] = technical(rows)
        returns_by_code[c["code"]] = daily_returns(rows)
        c["capm"] = capm(returns_by_code[c["code"]], market_ret)
        time.sleep(0.25)

    for c in top60:
        c["debtRatio"] = debt.get(c["code"])
        extra_risk = 0.0
        is_fin = any(k in (c["industry"] or "") for k in FINANCIAL_INDUSTRIES)
        if c["debtRatio"] is not None and not is_fin:
            if c["debtRatio"] > 85:
                extra_risk += 5
                c["riskNotes"].append(f"资产负债率{c['debtRatio']:.0f}%很高")
            elif c["debtRatio"] > 70:
                extra_risk += 3
                c["riskNotes"].append(f"资产负债率{c['debtRatio']:.0f}%偏高")
        if c.get("capm"):
            beta = c["capm"]["beta"]
            if beta > 1.5:
                extra_risk += 2
                c["riskNotes"].append(f"Beta {beta}，波动远高于大盘")
            elif beta > 1.2:
                extra_risk += 1
                c["riskNotes"].append(f"Beta {beta}，波动高于大盘")
        c["riskDeduction"] = round(c["riskDeduction"] + extra_risk, 1)
        tech_score = c["tech"]["techScore"] if c.get("tech") else 0
        c["scores"]["tech"] = tech_score
        c["totalScore"] = round(c["scores"]["value"] + c["scores"]["quality"]
                                + c["scores"]["growth"] + tech_score
                                - c["riskDeduction"], 1)
    top60.sort(key=lambda x: x["totalScore"], reverse=True)
    top20 = [c for c in top60 if c.get("tech")][:20]

    # DDM（Top20）
    for c in top20:
        divs = fetch_dividends(c["code"])
        time.sleep(0.3)
        if divs is None:
            c["ddm"] = {"applicable": False, "reason": "分红数据取数失败，标注缺口"}
            continue
        d0 = sum(v for d, v in divs if today - timedelta(days=365) < d <= today)
        years = {y: sum(v for d, v in divs if d.year == y)
                 for y in (today.year - 3, today.year - 2, today.year - 1)}
        stable = all(v > 0 for v in years.values()) and \
            min(years.values()) / max(years.values()) >= 0.4
        if not stable or d0 <= 0:
            c["ddm"] = {"applicable": False,
                        "reason": "近3年分红不稳定或近12个月无分红，DDM不适用",
                        "trailing12mDividend": round(d0, 3)}
            continue
        r_ = (c["capm"]["expectedReturnPct"] / 100) if c.get("capm") else None
        if not r_ or r_ <= 0.05:
            c["ddm"] = {"applicable": False,
                        "reason": "CAPM期望收益过低，DDM分母不稳定，不适用",
                        "trailing12mDividend": round(d0, 3)}
            continue
        values = {f"g{int(g * 100)}": round(d0 * (1 + g) / (r_ - g), 2)
                  for g in (0.0, 0.02, 0.04)}
        c["ddm"] = {"applicable": True, "trailing12mDividend": round(d0, 3),
                    "dividendYieldPct": round(d0 / c["price"] * 100, 2),
                    "discountRatePct": round(r_ * 100, 2), "values": values,
                    "vsPricePct": round((values["g2"] / c["price"] - 1) * 100, 1)}

    # 入选理由（基于真实字段的短句）
    for c in top20:
        reasons = []
        if c["peTtm"] and c["peTtm"] > 0:
            reasons.append(f"PE-TTM {c['peTtm']:.1f}，PB {c['pb']:.2f}，估值分{c['scores']['value']}/30")
        if c["roe"] is not None:
            reasons.append(f"ROE {c['roe']}%（{report_name}累计）")
        if c["profitGrowth"] is not None:
            reasons.append(f"净利同比{round(c['profitGrowth'], 1)}%")
        votes = c["tech"]["groupVotes"]
        bull = [g for g, v in votes.items() if v == 1]
        if bull:
            reasons.append("技术偏多组：" + "、".join(bull))
        c["reasons"] = reasons
        if not c["riskNotes"]:
            c["riskNotes"] = ["暂无实测风险信号，仍需看公告与业绩预告"]
        c.pop("preScore", None)
        c.pop("quoteTs", None)

    port = portfolio(top20, returns_by_code, market_ret)
    now = datetime.now(ZoneInfo('Asia/Shanghai'))
    intraday = now.hour < 15 or (now.hour == 15 and now.minute < 5)
    headline = (f"扫描{len(raw)}只，候选Top20最高分 {top20[0]['name']} "
                f"{top20[0]['totalScore']}分；错定价候选，未回测验证")
    out = {
        "generatedAt": now.strftime("%Y-%m-%d %H:%M"),
        "tradeDate": now.strftime("%Y-%m-%d"),
        "dataNote": "盘中价，收盘后15:40更新" if intraday
                    else "收盘后数据",
        "source": list_source + " + 东方财富业绩报表/分红 + 日K（" +
                  "、".join(sorted(kline_sources)) + "）",
        "headline": headline,
        "universe": {"total": total, "scanned": len(raw),
                     "poolAfterFilter": len(pool), "excluded": excluded,
                     "scope": "沪深A股（不含北交所）"},
        "financeReport": {"reportDate": report_date, "reportName": report_name,
                          "note": "ROE为报告期累计加权ROE，非年化"},
        "weights": {"value": 30, "quality": 25, "growth": 20, "tech": 15,
                    "risk": "扣分项"},
        "assumptions": {"riskFreeRatePct": RF * 100,
                        "marketPremiumPct": MARKET_PREMIUM * 100,
                        "note": "Rf与市场风险溢价为标注假设值，非实测；"
                                "溢价每±1%，E(R)约±Beta%"},
        "candidates": top20,
        "portfolio": port,
        "disclaimer": "错定价候选扫描，未回测验证，不是真套利，不构成投资建议。"
                      "财报按披露口径、退市股未纳入、交易摩擦未计，结论可能失效。",
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=1),
                              encoding="utf-8")
    print(f"已写入 {args.out}")
    for c in top20:
        print(f"{c['code']} {c['name']} 总分{c['totalScore']} "
              f"价值{c['scores']['value']} 质量{c['scores']['quality']} "
              f"成长{c['scores']['growth']} 技术{c['scores']['tech']} "
              f"扣{c['riskDeduction']} PE{c['peTtm']} ROE{c['roe']}")


if __name__ == "__main__":
    main()
