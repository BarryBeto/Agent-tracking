import os
import smtplib
from datetime import date, datetime, timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from functools import lru_cache
from typing import Dict, List, Optional, Tuple
from urllib.parse import quote_plus

import feedparser
import yfinance as yf
from apscheduler.schedulers.background import BackgroundScheduler
from flask import Flask, jsonify, render_template
from zoneinfo import ZoneInfo

app = Flask(__name__)

LONDON_TZ = ZoneInfo("Europe/London")

COVERAGE: Dict[str, Dict[str, Optional[str]]] = {
    "Exchanges": {
        "CBOE": "CBOE",
        "CME": "CME",
        "ICE": "ICE",
        "NASDAQ": "NDAQ",
        "MIAX": None,
        "LSEG": "LSEG.L",
        "Deutsche Boerse": "DB1.DE",
        "Euronext": "ENX.PA",
    },
    "Wealth/Crypto": {
        "Robinhood": "HOOD",
        "Circle": "CRCL",
        "Coinbase": "COIN",
        "Figure": None,
        "Interactive Brokers": "IBKR",
        "Raymond James": "RJF",
        "Stifel": "SF",
        "LPL": "LPLA",
        "Schwab": "SCHW",
        "Flatex": "FTK.DE",
        "Avanza": "AZA.ST",
        "Nordnet": "SAVE.ST",
    },
    "M&A Boutiques": {
        "Lazard": "LAZ",
        "Evercore": "EVR",
        "Perella Weinberg": "PWP",
        "PJT": "PJT",
        "Moelis": "MC",
        "Houlihan Lokey": "HLI",
        "Piper Sandler": "PIPR",
    },
    "Info Services": {
        "S&P Global": "SPGI",
        "Moodys": "MCO",
        "MSCI": "MSCI",
        "Equifax": "EFX",
        "Transunion": "TRU",
        "Fico": "FICO",
        "Experian": "EXPGY",
        "Verisk": "VRSK",
        "Factset": "FDS",
    },
    "Asset Managers": {
        "Amundi": "AMUN.PA",
        "DWS": "DWS.DE",
        "BlackRock": "BLK",
        "T Rowe": "TROW",
        "Invesco": "IVZ",
        "Ameriprise": "AMP",
        "AllianceBernstein": "AB",
    },
    "Alternatives": {
        "BAM": "BAM",
        "Blackstone": "BX",
        "KKR": "KKR",
        "Apollo": "APO",
        "Ares": "ARES",
        "Carlyle": "CG",
        "Blue Owl": "OWL",
        "TPG": "TPG",
        "Partners Group": "PGHN.SW",
        "ICG": "ICG.L",
        "CVC": "CVC.AS",
        "EQT": "EQT.ST",
    },
    "Fintech": {
        "Visa": "V",
        "Mastercard": "MA",
        "PayPal": "PYPL",
        "Block": "XYZ",
        "Adyen": "ADYEN.AS",
        "Toast": "TOST",
        "Shopify": "SHOP",
        "BILL": "BILL",
        "Fiserv": "FI",
        "FIS": "FIS",
        "Global Payments": "GPN",
        "Jack Henry": "JKHY",
        "WEX": "WEX",
        "Corpay": "CPAY",
        "Affirm": "AFRM",
        "Klarna": None,
        "SoFi": "SOFI",
        "Chime": None,
        "Marqeta": "MQ",
        "Shift4": "FOUR",
        "Wise": "WISE.L",
        "Remitly": "RELY",
        "Western Union": "WU",
    },
}


def _all_tracked_tickers() -> List[str]:
    tickers: List[str] = []
    for companies in COVERAGE.values():
        for ticker in companies.values():
            if ticker:
                tickers.append(ticker)
    return sorted(set(tickers))


def _previous_friday(reference_london_date: date) -> date:
    days_since_friday = (reference_london_date.weekday() - 4) % 7
    if days_since_friday == 0:
        days_since_friday = 7
    return reference_london_date - timedelta(days=days_since_friday)


def _returns_since_prior_friday(tickers: List[str]) -> Tuple[Dict[str, float], str]:
    """Return pct change from close on/after prior Friday to latest close."""
    if not tickers:
        return {}, ""

    london_now = datetime.now(tz=LONDON_TZ)
    prior_friday = _previous_friday(london_now.date())
    start_date = prior_friday.isoformat()

    history = yf.download(
        tickers=tickers,
        start=start_date,
        interval="1d",
        auto_adjust=True,
        progress=False,
        threads=True,
        group_by="ticker",
    )

    results: Dict[str, float] = {}
    for ticker in tickers:
        try:
            closes = history[ticker]["Close"].dropna()
        except Exception:
            try:
                closes = history["Close"].dropna()
            except Exception:
                continue

        if closes.empty:
            continue
        start_price = float(closes.iloc[0])
        end_price = float(closes.iloc[-1])
        if start_price == 0:
            continue
        results[ticker] = ((end_price - start_price) / start_price) * 100

    return results, start_date


@lru_cache(maxsize=512)
def _news_for_query(query: str, max_items: int = 3) -> List[Dict[str, str]]:
    feed = feedparser.parse(
        f"https://news.google.com/rss/search?q={quote_plus(query)}&hl=en-GB&gl=GB&ceid=GB:en"
    )
    stories: List[Dict[str, str]] = []
    for entry in feed.entries[:max_items]:
        summary = (entry.get("summary", "") or "").replace("<b>", "").replace("</b>", "")
        stories.append(
            {
                "title": entry.get("title", "No title"),
                "summary": summary[:220] + ("..." if len(summary) > 220 else ""),
                "link": entry.get("link", ""),
            }
        )
    return stories


def build_report() -> Dict:
    tickers = _all_tracked_tickers()
    returns, period_start = _returns_since_prior_friday(tickers)

    sectors = []
    details = {}
    for sector, companies in COVERAGE.items():
        stocks = []
        for company, ticker in companies.items():
            stocks.append(
                {
                    "company": company,
                    "ticker": ticker,
                    "return_since_friday": returns.get(ticker) if ticker else None,
                }
            )

        sorted_stocks = sorted(
            stocks,
            key=lambda row: row["return_since_friday"] if row["return_since_friday"] is not None else -9999,
            reverse=True,
        )
        valid = [r["return_since_friday"] for r in sorted_stocks if r["return_since_friday"] is not None]
        sector_avg = (sum(valid) / len(valid)) if valid else None

        sectors.append(
            {
                "sub_sector": sector,
                "avg_return_since_friday": sector_avg,
                "count_with_data": len(valid),
            }
        )
        details[sector] = sorted_stocks

    sectors.sort(key=lambda r: r["avg_return_since_friday"] if r["avg_return_since_friday"] is not None else -9999, reverse=True)

    return {
        "as_of": datetime.now(tz=LONDON_TZ).isoformat(),
        "period_start": period_start,
        "sectors": sectors,
        "details": details,
    }


def send_email_alert(report: Dict) -> None:
    recipient = os.getenv("ALERT_EMAIL_TO")
    sender = os.getenv("ALERT_EMAIL_FROM")
    smtp_host = os.getenv("SMTP_HOST")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER")
    smtp_password = os.getenv("SMTP_PASSWORD")

    if not all([recipient, sender, smtp_host, smtp_user, smtp_password]):
        app.logger.warning("Skipping email: SMTP/email env vars not fully configured.")
        return

    lines = [
        f"Weekly Coverage Report ({report['as_of']})",
        f"Period start (prior Friday): {report['period_start']}",
        "",
        "Sub-sector average performance:",
    ]
    for row in report["sectors"]:
        if row["avg_return_since_friday"] is None:
            continue
        lines.append(f"- {row['sub_sector']}: {row['avg_return_since_friday']:.2f}%")

    msg = MIMEMultipart()
    msg["Subject"] = "Weekly Coverage Performance Report"
    msg["From"] = sender
    msg["To"] = recipient
    msg.attach(MIMEText("\n".join(lines), "plain"))

    with smtplib.SMTP(smtp_host, smtp_port) as server:
        server.starttls()
        server.login(smtp_user, smtp_password)
        server.sendmail(sender, [recipient], msg.as_string())


def weekly_job() -> None:
    report = build_report()
    send_email_alert(report)


scheduler = BackgroundScheduler(timezone="Europe/London")
scheduler.add_job(weekly_job, trigger="cron", day_of_week="fri", hour=22, minute=0)
scheduler.start()


@app.route("/")
def home():
    return render_template("index.html", report=build_report())


@app.route("/api/report")
def api_report():
    return jsonify(build_report())


@app.route("/api/news/<ticker>")
def api_news(ticker: str):
    query = ticker
    for companies in COVERAGE.values():
        for company, known_ticker in companies.items():
            if known_ticker == ticker:
                query = f"{company} {ticker} stock"
                break
    return jsonify({"ticker": ticker, "stories": _news_for_query(query, 3)})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "8000")), debug=True)
