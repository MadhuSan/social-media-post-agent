import unittest

from backend.app.services.passwords import hash_password, verify_password


class PasswordHashTests(unittest.TestCase):
    def test_hash_verifies_only_the_original_password(self):
        encoded = hash_password("correct horse battery staple")

        self.assertNotIn("correct horse battery staple", encoded)
        self.assertTrue(verify_password("correct horse battery staple", encoded))
        self.assertFalse(verify_password("incorrect password", encoded))

    def test_malformed_hash_is_rejected(self):
        self.assertFalse(verify_password("password", "not-a-password-hash"))
        self.assertFalse(verify_password("password", "scrypt$00$00"))


if __name__ == "__main__":
    unittest.main()
