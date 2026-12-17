import unittest
from datetime import datetime, timedelta, timezone

from backend.app.services.billing_rules import (
    PRICES,
    has_access,
    trial_end,
)


class BillingTests(unittest.TestCase):
    def test_trial_prices_follow_billing_region(self):
        expected = {
            "APAC": ("INR", 150_000, "razorpay"),
            "US": ("USD", 50_000, "stripe"),
            "EMEA": ("EUR", 50_000, "stripe"),
        }
        self.assertEqual(PRICES, expected)

    def test_new_trial_has_thirty_days_of_access(self):
        started = datetime.now(timezone.utc)
        ends_at = trial_end(started)

        self.assertEqual(ends_at - started, timedelta(days=30))
        self.assertTrue(has_access("trial", "APAC", ends_at, None, started))

    def test_expired_trial_and_period_do_not_have_access(self):
        now = datetime.now(timezone.utc)
        self.assertFalse(
            has_access(
                "trial",
                "US",
                now - timedelta(seconds=1),
                None,
                now,
            )
        )
        self.assertFalse(
            has_access(
                "active",
                "US",
                None,
                now - timedelta(seconds=1),
                now,
            )
        )

    def test_legacy_accounts_remain_active(self):
        self.assertTrue(has_access("active", "LEGACY", None, None))


if __name__ == "__main__":
    unittest.main()
