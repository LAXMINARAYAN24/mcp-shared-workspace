import unittest

from app import double


class CounterTest(unittest.TestCase):
    def test_positive(self):
        self.assertEqual(double(6), 12)

    def test_negative(self):
        self.assertEqual(double(-1), -2)
