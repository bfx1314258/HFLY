from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any


SUGGESTED_X_USERS = [
    {"label": "Elon Musk", "handle": "elonmusk", "reason": "经常影响科技与电动车板块情绪"},
    {"label": "Jim Cramer", "handle": "jimcramer", "reason": "财经节目主持人，常点评个股"},
    {"label": "Cathie Wood", "handle": "CathieDWood", "reason": "ARK Invest 相关观点常涉及成长股"},
    {"label": "Chamath Palihapitiya", "handle": "chamath", "reason": "科技投资人，常讨论上市公司"},
    {"label": "Bill Ackman", "handle": "BillAckman", "reason": "知名基金经理，公开表达投资观点"},
]

SAMPLE_USER = {
    "id": "sample-user",
    "name": "Sample Market Commentator",
    "username": "sample_investor",
    "description": "示例账号：用于在没有 X API Token 时验证分析流程。",
    "verified": False,
    "public_metrics": {"followers_count": 128000, "tweet_count": 3200},
}

SAMPLE_TWEETS = [
    {
        "id": "sample-1",
        "text": "Long-term AI demand still looks strong. I remain bullish on $NVDA after the latest earnings reset.",
        "created_at": "2024-05-24T14:32:00Z",
        "public_metrics": {"like_count": 1240, "retweet_count": 180},
    },
    {
        "id": "sample-2",
        "text": "Watching $AAPL closely after the services update. This is not a buy call, but it is on my list.",
        "created_at": "2024-06-11T16:05:00Z",
        "public_metrics": {"like_count": 860, "retweet_count": 94},
    },
    {
        "id": "sample-3",
        "text": "Tesla execution risk is still high, but I am bullish on $TSLA if margins stabilize.",
        "created_at": "2024-04-24T15:15:00Z",
        "public_metrics": {"like_count": 730, "retweet_count": 111},
    },
]

COMMON_TICKER_ALIASES = {
    "apple": "AAPL",
    "tesla": "TSLA",
    "nvidia": "NVDA",
    "microsoft": "MSFT",
    "amazon": "AMZN",
    "google": "GOOGL",
    "alphabet": "GOOGL",
    "meta": "META",
    "netflix": "NFLX",
}

RECOMMENDATION_KEYWORDS = [
    "buy",
    "bullish",
    "long",
    "accumulate",
    "own",
    "recommend",
    "买入",
    "看多",
    "做多",
    "推荐",
    "持有",
]

CASHTAG_RE = re.compile(r"(?<![A-Za-z0-9_])\$([A-Za-z][A-Za-z0-9.]{0,9})(?=\b|[^A-Za-z0-9_])")
HANDLE_RE = re.compile(r"^[A-Za-z0-9_]{1,15}$")


class AppError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


@dataclass(frozen=True)
class PricePoint:
    symbol: str
    price: float
    currency: str
    as_of: str


def parse_x_handle(raw_value: str) -> str:
    value = raw_value.strip()
    if not value:
        raise AppError("missing_x_url", "请输入 X 用户主页地址或 @用户名。")

    if value.startswith("@"):
        value = value[1:]

    if HANDLE_RE.fullmatch(value):
        return value

    parsed = urllib.parse.urlparse(value if "://" in value else f"https://{value}")
    host = parsed.netloc.lower()
    if host.startswith("www."):
        host = host[4:]

    if host not in {"x.com", "twitter.com", "mobile.twitter.com"}:
        raise AppError("invalid_x_url", "只支持 x.com 或 twitter.com 用户主页地址。")

    path_parts = [part for part in parsed.path.split("/") if part]
    if not path_parts:
        raise AppError("missing_handle", "X 地址中没有找到用户名。")

    handle = path_parts[0]
    if handle.lower() in {"i", "home", "search", "explore", "notifications", "messages"}:
        raise AppError("invalid_handle", "请输入具体用户主页地址，而不是 X 功能页。")
    if not HANDLE_RE.fullmatch(handle):
        raise AppError("invalid_handle", "X 用户名格式不正确。")
    return handle


def extract_symbols(text: str) -> list[str]:
    symbols: set[str] = set()
    for match in CASHTAG_RE.finditer(text):
        symbol = match.group(1).upper().replace(".", "-")
        if 1 <= len(symbol) <= 10:
            symbols.add(symbol)

    lowered = text.lower()
    for alias, symbol in COMMON_TICKER_ALIASES.items():
        if re.search(rf"(?<![a-z]){re.escape(alias)}(?![a-z])", lowered):
            symbols.add(symbol)

    return sorted(symbols)


def recommendation_signal(text: str) -> str:
    lowered = text.lower()
    if any(keyword in lowered for keyword in RECOMMENDATION_KEYWORDS):
        return "recommendation"
    return "mention"


def parse_x_datetime(value: str) -> datetime:
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def price_change(recommendation_price: float, current_price: float) -> dict[str, float]:
    absolute = round(current_price - recommendation_price, 2)
    percent = round((absolute / recommendation_price) * 100, 2)
    return {"absolute": absolute, "percent": percent}


class XClient:
    def __init__(self, bearer_token: str | None = None, base_url: str | None = None) -> None:
        self.bearer_token = bearer_token or os.getenv("X_BEARER_TOKEN")
        self.base_url = (base_url or os.getenv("X_API_BASE_URL") or "https://api.twitter.com/2").rstrip("/")

    def ensure_configured(self) -> None:
        if not self.bearer_token:
            raise AppError(
                "missing_x_token",
                "缺少 X_BEARER_TOKEN，无法实时拉取 X 数据。可以先点击“加载示例数据”验证流程。",
                503,
            )

    def _request(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        self.ensure_configured()
        query = urllib.parse.urlencode(params, doseq=True)
        request = urllib.request.Request(
            f"{self.base_url}{path}?{query}",
            headers={"Authorization": f"Bearer {self.bearer_token}", "User-Agent": "x-stock-tracker/1.0"},
        )
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")
            raise AppError("x_api_error", f"X API 请求失败：HTTP {exc.code} {detail}", exc.code) from exc
        except urllib.error.URLError as exc:
            raise AppError("x_network_error", f"连接 X API 失败：{exc.reason}", 502) from exc

    def fetch_user(self, handle: str) -> dict[str, Any]:
        payload = self._request(
            f"/users/by/username/{urllib.parse.quote(handle)}",
            {
                "user.fields": "created_at,description,profile_image_url,public_metrics,verified,verified_type",
            },
        )
        user = payload.get("data")
        if not user:
            raise AppError("x_user_not_found", "没有找到这个 X 用户。", 404)
        return user

    def fetch_recent_tweets(self, user_id: str, max_results: int = 25) -> list[dict[str, Any]]:
        result_count = min(max(max_results, 5), 100)
        payload = self._request(
            f"/users/{urllib.parse.quote(user_id)}/tweets",
            {
                "max_results": result_count,
                "exclude": ["retweets", "replies"],
                "tweet.fields": "created_at,public_metrics,lang",
            },
        )
        return payload.get("data") or []


class YahooFinanceClient:
    base_url = "https://query1.finance.yahoo.com/v8/finance/chart"

    def _chart(self, symbol: str, params: dict[str, Any]) -> dict[str, Any]:
        query = urllib.parse.urlencode(params)
        request = urllib.request.Request(
            f"{self.base_url}/{urllib.parse.quote(symbol)}?{query}",
            headers={"User-Agent": "Mozilla/5.0 x-stock-tracker/1.0"},
        )
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise AppError("quote_api_error", f"{symbol} 行情请求失败：HTTP {exc.code}", exc.code) from exc
        except urllib.error.URLError as exc:
            raise AppError("quote_network_error", f"{symbol} 行情连接失败：{exc.reason}", 502) from exc

        result = payload.get("chart", {}).get("result") or []
        if not result:
            raise AppError("quote_not_found", f"没有找到 {symbol} 的行情数据。", 404)
        return result[0]

    def current_price(self, symbol: str) -> PricePoint:
        chart = self._chart(symbol, {"range": "1d", "interval": "1m"})
        meta = chart.get("meta", {})
        price = meta.get("regularMarketPrice") or meta.get("previousClose")
        if price is None:
            closes = chart.get("indicators", {}).get("quote", [{}])[0].get("close", [])
            price = next((close for close in reversed(closes) if close is not None), None)
        if price is None:
            raise AppError("current_price_missing", f"没有找到 {symbol} 的现价。", 404)
        as_of_timestamp = meta.get("regularMarketTime")
        as_of = (
            datetime.fromtimestamp(as_of_timestamp, tz=timezone.utc).isoformat()
            if as_of_timestamp
            else datetime.now(timezone.utc).isoformat()
        )
        return PricePoint(symbol=symbol, price=round(float(price), 4), currency=meta.get("currency", "USD"), as_of=as_of)

    def historical_close(self, symbol: str, recommendation_date: date) -> PricePoint:
        start = datetime.combine(recommendation_date, datetime.min.time(), tzinfo=timezone.utc)
        end = start + timedelta(days=7)
        chart = self._chart(
            symbol,
            {
                "period1": int(start.timestamp()),
                "period2": int(end.timestamp()),
                "interval": "1d",
                "events": "history",
            },
        )
        timestamps = chart.get("timestamp") or []
        closes = chart.get("indicators", {}).get("quote", [{}])[0].get("close", [])
        currency = chart.get("meta", {}).get("currency", "USD")
        for timestamp, close in zip(timestamps, closes):
            if close is None:
                continue
            close_date = datetime.fromtimestamp(timestamp, tz=timezone.utc).date()
            if close_date >= recommendation_date:
                return PricePoint(
                    symbol=symbol,
                    price=round(float(close), 4),
                    currency=currency,
                    as_of=close_date.isoformat(),
                )
        raise AppError("historical_price_missing", f"没有找到 {symbol} 在推荐日期附近的收盘价。", 404)


def tweet_url(username: str, tweet_id: str) -> str:
    if tweet_id.startswith("sample-"):
        return ""
    return f"https://x.com/{username}/status/{tweet_id}"


def analyze_tweets(
    user: dict[str, Any],
    tweets: list[dict[str, Any]],
    quote_client: YahooFinanceClient,
) -> list[dict[str, Any]]:
    username = user.get("username", "")
    rows: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()

    for tweet in tweets:
        symbols = extract_symbols(tweet.get("text", ""))
        if not symbols:
            continue

        created_at = parse_x_datetime(tweet["created_at"])
        signal = recommendation_signal(tweet.get("text", ""))
        for symbol in symbols:
            key = (tweet["id"], symbol)
            if key in seen:
                continue
            seen.add(key)

            row: dict[str, Any] = {
                "symbol": symbol,
                "signal": signal,
                "tweet_id": tweet["id"],
                "tweet_url": tweet_url(username, tweet["id"]),
                "tweet_text": tweet.get("text", ""),
                "tweet_created_at": created_at.isoformat(),
                "public_metrics": tweet.get("public_metrics", {}),
            }
            try:
                recommendation = quote_client.historical_close(symbol, created_at.date())
                current = quote_client.current_price(symbol)
                change = price_change(recommendation.price, current.price)
                row.update(
                    {
                        "recommendation_price": recommendation.price,
                        "recommendation_price_date": recommendation.as_of,
                        "current_price": current.price,
                        "current_price_time": current.as_of,
                        "currency": current.currency or recommendation.currency,
                        "change_absolute": change["absolute"],
                        "change_percent": change["percent"],
                        "price_status": "ok",
                    }
                )
            except AppError as exc:
                row.update({"price_status": "error", "price_error": exc.message})
            rows.append(row)

    return sorted(rows, key=lambda row: (row["signal"] == "recommendation", row["tweet_created_at"]), reverse=True)


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    priced = [row for row in rows if row.get("price_status") == "ok"]
    winners = [row for row in priced if row.get("change_percent", 0) > 0]
    return {
        "mentions": len(rows),
        "priced": len(priced),
        "positive": len(winners),
        "average_change_percent": round(sum(row["change_percent"] for row in priced) / len(priced), 2) if priced else None,
    }


def analyze_user(
    x_url: str,
    x_client: XClient | None = None,
    quote_client: YahooFinanceClient | None = None,
    sample: bool = False,
    max_results: int = 25,
) -> dict[str, Any]:
    quote_client = quote_client or YahooFinanceClient()
    if sample:
        user = SAMPLE_USER
        tweets = SAMPLE_TWEETS
        handle = user["username"]
    else:
        handle = parse_x_handle(x_url)
        x_client = x_client or XClient()
        user = x_client.fetch_user(handle)
        tweets = x_client.fetch_recent_tweets(user["id"], max_results=max_results)

    rows = analyze_tweets(user, tweets, quote_client)
    return {
        "ok": True,
        "handle": handle,
        "user": user,
        "tweet_count": len(tweets),
        "rows": rows,
        "summary": summarize(rows),
        "suggested_users": SUGGESTED_X_USERS,
    }

