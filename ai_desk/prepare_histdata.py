"""Offline HistData Generic ASCII tick ZIP -> research OHLC + FX CSV.

Input is user-acquired HistData XAUUSD and EURUSD tick ZIPs. Never downloads data,
uses a broker, or places orders. HistData states timestamps use fixed EST (UTC-5),
without daylight-saving adjustments: https://www.histdata.com/f-a-q/
The output is a research approximation, not Vantage quotes or guaranteed fills.
"""
import argparse
import bisect
import csv
from datetime import datetime, timedelta, timezone
import json
import math
import re
import zipfile

HEADER = ["timestamp", "open", "high", "low", "close",
          "eur_per_usd_open", "eur_per_usd_close"]
EST = timezone(timedelta(hours=-5))
PATTERN = re.compile(rb"\d{8} \d{9}\Z")


def utc(t):
    return datetime.strptime(t.decode("ascii"), "%Y%m%d %H%M%S%f").replace(
        tzinfo=EST).astimezone(timezone.utc)


def quotes(path, symbol):
    """Yield validated timestamp, midpoint, and full spread from one local ZIP."""
    with zipfile.ZipFile(path) as archive:
        members = [item for item in archive.namelist()
                   if item.lower().endswith(".csv")]
        if len(members) != 1 or symbol not in members[0].upper():
            raise ValueError(f"{path}: expected exactly one {symbol} CSV member")
        with archive.open(members[0]) as stream:
            for n, line in enumerate(stream, 1):
                try:
                    t, bid, ask, _volume = line.strip().split(b",")
                    if not PATTERN.fullmatch(t):
                        raise ValueError("invalid timestamp")
                    b, a = float(bid), float(ask)
                    if not (math.isfinite(b) and math.isfinite(a) and 0 < b <= a):
                        raise ValueError("invalid/crossed quote")
                    h, m, s = int(t[9:11]), int(t[11:13]), int(t[13:15])
                    if h > 23 or m > 59 or s > 59:
                        raise ValueError("invalid clock")
                except ValueError as exc:
                    raise ValueError(f"{path} row {n}: {exc}") from exc
                yield t, b + (a - b) / 2, a - b


def prepare(xau_path, eurusd_path, minutes=15, fx_age_seconds=30):
    """Return rows and quality report; no silent gap imputation.

    Equal timestamps use source order (first for open and last for close);
    min/max compare all midpoint observations. This is equivalent to stable
    chronological sorting for each bucket without holding all XAU ticks in RAM.
    EURUSD conversion uses the last timestamp strictly before each XAU first/last
    tick (not even a same-second quote), capped by the stated max age.
    """
    if minutes < 1 or 60 % minutes:
        raise ValueError("bar minutes must be a positive divisor of 60")
    if fx_age_seconds < 1 or not math.isfinite(fx_age_seconds):
        raise ValueError("fx_age_seconds must be finite and positive")
    bars = {}
    last = b""
    n_gold, reverse_gold = 0, 0
    for t, mid, _spread in quotes(xau_path, "XAUUSD"):
        reverse_gold += t < last
        last = t
        n_gold += 1
        bucket = t[:11] + f"{int(t[11:13]) // minutes * minutes:02d}".encode() + b"00000"
        if bucket not in bars:
            bars[bucket] = [t, t, mid, mid, mid, mid]
            continue
        row = bars[bucket]
        if t < row[0]:
            row[0], row[2] = t, mid
        if t >= row[1]:
            row[1], row[5] = t, mid
        row[3], row[4] = max(row[3], mid), min(row[4], mid)
    fx = {}
    last = b""
    n_fx, reverse_fx = 0, 0
    for t, mid, _spread in quotes(eurusd_path, "EURUSD"):
        reverse_fx += t < last
        last = t
        n_fx += 1
        fx[t] = mid
    if not bars or not fx:
        raise ValueError("no quotes")
    fxkeys = sorted(fx)

    def convert(t):
        idx = bisect.bisect_left(fxkeys, t) - 1
        if idx < 0:
            return None
        before = fxkeys[idx]
        age = (utc(t) - utc(before)).total_seconds()
        return 1 / fx[before] if 0 < age <= fx_age_seconds else None

    rows = []
    for key, row in sorted(bars.items()):
        ts = utc(key)
        o, c = convert(row[0]), convert(row[1])
        if o is None or c is None:
            continue
        rows.append([ts.isoformat(), *row[2:], o, c])
    if not rows:
        raise ValueError("no bars with adequate prior FX coverage")
    return rows, {
        "source": "HistData generic ASCII tick ZIPs; third-party research only",
        "timestamp_basis": "fixed EST source -> UTC bar open",
        "price_basis": "tick midpoint",
        "bar_minutes": minutes, "max_prior_fx_seconds": fx_age_seconds,
        "xau_ticks": n_gold, "xau_reverse_transitions": reverse_gold,
        "eurusd_ticks": n_fx, "eurusd_reverse_transitions": reverse_fx,
        "nonempty_xau_bars": len(bars),
        "output_bars": len(rows), "bars_dropped_for_fx": len(bars) - len(rows),
        "first_utc": rows[0][0], "last_utc": rows[-1][0],
        "limitations": "missing intervals not filled; tick midpoint OHLC does not model actual Vantage execution"
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xau_zip")
    parser.add_argument("eurusd_zip")
    parser.add_argument("output_csv")
    parser.add_argument("--minutes", type=int, default=15)
    parser.add_argument("--fx-age-seconds", type=float, default=30)
    args = parser.parse_args()
    rows, report = prepare(args.xau_zip, args.eurusd_zip, args.minutes,
                           args.fx_age_seconds)
    # Exclusive create prevents accidental overwrite of an existing research dataset.
    with open(args.output_csv, "x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(HEADER)
        writer.writerows(rows)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
