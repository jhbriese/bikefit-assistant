"""Passwort-Hashing der Benutzerverwaltung."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app import auth  # noqa: E402


class PasswordTests(unittest.TestCase):
    def test_roundtrip(self):
        h = auth.hash_password("Sattel2026")
        self.assertTrue(h.startswith("scrypt$"))
        self.assertTrue(auth.verify_password("Sattel2026", h))
        self.assertFalse(auth.verify_password("sattel2026", h))

    def test_salted(self):
        self.assertNotEqual(auth.hash_password("abcdefgh"), auth.hash_password("abcdefgh"))

    def test_garbage_hash(self):
        self.assertFalse(auth.verify_password("x", "kaputt"))


if __name__ == "__main__":
    unittest.main()
