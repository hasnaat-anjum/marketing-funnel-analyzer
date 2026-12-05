"""Tests for integer-cents money handling."""

import unittest

from funnel_analyzer.money import format_cents, parse_money_to_cents


class TestParseMoney(unittest.TestCase):
    def test_plain_integer_string(self):
        self.assertEqual(parse_money_to_cents("250"), 25000)

    def test_decimal_string(self):
        self.assertEqual(parse_money_to_cents("250.50"), 25050)

    def test_dollar_sign(self):
        self.assertEqual(parse_money_to_cents("$1,234.56"), 123456)

    def test_commas(self):
        self.assertEqual(parse_money_to_cents("1,000,000"), 100000000)

    def test_single_cent(self):
        self.assertEqual(parse_money_to_cents("0.01"), 1)

    def test_no_cents(self):
        self.assertEqual(parse_money_to_cents("99"), 9900)

    def test_one_decimal_place(self):
        self.assertEqual(parse_money_to_cents("10.5"), 1050)

    def test_empty_string_is_zero(self):
        self.assertEqual(parse_money_to_cents(""), 0)

    def test_none_is_zero(self):
        self.assertEqual(parse_money_to_cents(None), 0)

    def test_int_passthrough(self):
        self.assertEqual(parse_money_to_cents(12345), 12345)

    def test_float_rounds_to_cent(self):
        # Floats are only accepted from internal use; they round cleanly.
        self.assertEqual(parse_money_to_cents(10.25), 1025)
        self.assertEqual(parse_money_to_cents(0.1), 10)

    def test_negative_minus(self):
        self.assertEqual(parse_money_to_cents("-50"), -5000)

    def test_negative_parentheses(self):
        self.assertEqual(parse_money_to_cents("(25.00)"), -2500)

    def test_negative_dollar(self):
        self.assertEqual(parse_money_to_cents("-$12.34"), -1234)

    def test_whitespace_tolerated(self):
        self.assertEqual(parse_money_to_cents("  $ 45.00  "), 4500)

    def test_zero(self):
        self.assertEqual(parse_money_to_cents("0"), 0)
        self.assertEqual(parse_money_to_cents("0.00"), 0)

    def test_invalid_word(self):
        with self.assertRaises(ValueError):
            parse_money_to_cents("abc")

    def test_invalid_three_decimal_places(self):
        with self.assertRaises(ValueError):
            parse_money_to_cents("10.123")

    def test_invalid_mixed(self):
        with self.assertRaises(ValueError):
            parse_money_to_cents("12a.50")

    def test_bool_rejected(self):
        with self.assertRaises(ValueError):
            parse_money_to_cents(True)


class TestFormatCents(unittest.TestCase):
    def test_zero(self):
        self.assertEqual(format_cents(0), "$0.00")

    def test_dollars_and_cents(self):
        self.assertEqual(format_cents(123456), "$1,234.56")

    def test_thousands_separator(self):
        self.assertEqual(format_cents(1000000), "$10,000.00")

    def test_single_cent(self):
        self.assertEqual(format_cents(1), "$0.01")

    def test_ninety_nine_cents(self):
        self.assertEqual(format_cents(99), "$0.99")

    def test_negative(self):
        self.assertEqual(format_cents(-2500), "-$25.00")

    def test_round_trip(self):
        for cents in [0, 1, 99, 100, 12345, 999999, -500]:
            self.assertEqual(parse_money_to_cents(format_cents(cents)), cents)

    def test_no_float_drift(self):
        # 0.1 + 0.2 style drift must never appear: cents stay exact.
        total = sum(parse_money_to_cents(v) for v in ["0.10", "0.20", "0.30"])
        self.assertEqual(total, 60)
        self.assertEqual(format_cents(total), "$0.60")


if __name__ == "__main__":
    unittest.main()
