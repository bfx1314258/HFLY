from __future__ import annotations

import unittest

from x_stock_tracker.services import (
    AppError,
    PricePoint,
    analyze_tweets,
    parse_x_handle,
    price_change,
    recommendation_signal,
    extract_symbols,
)


class FakeQuoteClient:
    def historical_close(self, symbol, recommendation_date):
        return PricePoint(symbol=symbol, price={"AAPL": 100.0, "NVDA": 50.0, "TSLA": 200.0}[symbol], currency="USD", as_of=str(recommendation_date))

    def current_price(self, symbol):
        return PricePoint(symbol=symbol, price={"AAPL": 125.0, "NVDA": 75.0, "TSLA": 180.0}[symbol], currency="USD", as_of="2026-06-01T00:00:00+00:00")


class ServiceTests(unittest.TestCase):
    def test_parse_x_handle_accepts_urls_and_handles(self):
        self.assertEqual(parse_x_handle("@jimcramer"), "jimcramer")
        self.assertEqual(parse_x_handle("https://x.com/elonmusk/status/123"), "elonmusk")
        self.assertEqual(parse_x_handle("twitter.com/CathieDWood"), "CathieDWood")

    def test_parse_x_handle_rejects_non_x_url(self):
        with self.assertRaises(AppError) as raised:
            parse_x_handle("https://example.com/not-x")
        self.assertEqual(raised.exception.code, "invalid_x_url")

    def test_extract_symbols_from_cashtags_and_company_aliases(self):
        symbols = extract_symbols("Bullish on $nvda, watching Apple and Tesla. Ignore $TOOLONG12345.")
        self.assertEqual(symbols, ["AAPL", "NVDA", "TSLA"])

    def test_recommendation_signal_detects_buy_language(self):
        self.assertEqual(recommendation_signal("I remain bullish on $NVDA"), "recommendation")
        self.assertEqual(recommendation_signal("$AAPL earnings tonight"), "mention")

    def test_price_change(self):
        self.assertEqual(price_change(100.0, 125.0), {"absolute": 25.0, "percent": 25.0})

    def test_analyze_tweets_builds_price_rows(self):
        rows = analyze_tweets(
            {"username": "sample"},
            [
                {
                    "id": "1",
                    "text": "I am bullish on $AAPL and $TSLA",
                    "created_at": "2024-01-02T15:00:00Z",
                    "public_metrics": {"like_count": 10},
                }
            ],
            FakeQuoteClient(),
        )
        self.assertEqual(len(rows), 2)
        apple = next(row for row in rows if row["symbol"] == "AAPL")
        self.assertEqual(apple["price_status"], "ok")
        self.assertEqual(apple["change_percent"], 25.0)
        self.assertEqual(apple["tweet_url"], "https://x.com/sample/status/1")


if __name__ == "__main__":
    unittest.main()

