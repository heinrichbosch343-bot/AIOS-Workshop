"""Payment links on invoices. No network: Yoco is faked."""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps" / "boschai-backend"))
from services import yoco  # noqa: E402


class Reply:
    def __init__(self, status=201, payload=None):
        self.status_code = status
        self._payload = payload if payload is not None else {"url": "https://pay.yoco.com/r/abc"}

    def json(self):
        return self._payload


class CreateLink(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, {"YOCO_API_KEY": "test-key"})
        self.env.start()
        self.addCleanup(self.env.stop)

    def make(self, amount, reply=None, currency="ZAR"):
        with mock.patch.object(yoco.httpx, "post", return_value=reply or Reply()) as post:
            url = yoco.create_link("BOSCHLY-2026-099", amount, "Test Client", currency)
        return url, post

    def test_sends_cents_and_returns_the_url(self):
        url, post = self.make(200)
        self.assertEqual(url, "https://pay.yoco.com/r/abc")
        body = post.call_args.kwargs["json"]
        self.assertEqual(body["amount"], {"amount": 20000, "currency": "ZAR"})
        self.assertEqual(body["customer_reference"], "BOSCHLY-2026-099")
        self.assertEqual(post.call_args.kwargs["headers"]["Authorization"], "Bearer test-key")

    def test_cents_are_exact(self):
        _, post = self.make(2499.995)
        self.assertEqual(post.call_args.kwargs["json"]["amount"]["amount"], 250000)

    def test_no_key_means_no_link_and_no_call(self):
        with mock.patch.dict(os.environ, {"YOCO_API_KEY": ""}):
            url, post = self.make(200)
            self.assertFalse(yoco.configured())
        self.assertIsNone(url)
        post.assert_not_called()

    def test_other_currencies_and_tiny_amounts_get_no_link(self):
        for amount, currency in ((200, "USD"), (1.99, "ZAR"), (0, "ZAR")):
            url, post = self.make(amount, currency=currency)
            self.assertIsNone(url)
            post.assert_not_called()

    def test_refusal_raises(self):
        with self.assertRaises(yoco.YocoError):
            self.make(200, Reply(401, {"detail": "no"}))

    def test_only_a_yoco_https_address_is_accepted(self):
        for bad in ({}, {"url": "http://pay.yoco.com/r/a"}, {"url": "https://evil.example/yoco.com"},
                    {"url": "https://pay.yoco.com.evil.example/r/a"}):
            with self.assertRaises(yoco.YocoError):
                self.make(200, Reply(201, bad))

    def test_pay_block_is_empty_without_a_link(self):
        self.assertEqual(yoco.pay_block(None), "")
        self.assertIn('href="https://pay.yoco.com/r/abc"', yoco.pay_block("https://pay.yoco.com/r/abc"))


if __name__ == "__main__":
    unittest.main()
