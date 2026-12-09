import time
import unittest

from erp.core.identity import AccessDenied, identity_from_claims


class AccessTests(unittest.TestCase):
    def claims(self, **changes):
        return {"is_logged_in": True, "iss": "https://accounts.google.com", "email_verified": True,
                "sub": "isolated-subject", "email": "authorized@example.invalid", "exp": time.time() + 300,
                **changes}

    def test_verified_allowlisted_google_identity(self):
        identity = identity_from_claims(self.claims(), ["AUTHORIZED@example.invalid"])
        self.assertEqual(identity.subject, "isolated-subject")

    def test_denies_missing_unverified_expired_or_unlisted(self):
        for changes in ({"is_logged_in": False}, {"email_verified": False}, {"exp": 0},
                        {"iss": "https://another-provider.invalid"}, {"email": "other@example.invalid"},
                        {"exp": "invalid"}, {"exp": float("nan")}, {"sub": ""}):
            with self.subTest(changes=changes), self.assertRaises(AccessDenied):
                identity_from_claims(self.claims(**changes), ["authorized@example.invalid"])

    def test_denies_malformed_authenticated_claims(self):
        for changes in ({"sub": None}, {"sub": 123}, {"sub": []},
                        {"iss": []}, {"iss": {}}, {"email": None},
                        {"exp": float("inf")}, {"exp": "Infinity"},
                        {"exp": 10 ** 1000}, {"exp": str(time.time() + 300)},
                        {"is_logged_in": "true"}):
            with self.subTest(fields=list(changes)), self.assertRaises(AccessDenied):
                identity_from_claims(self.claims(**changes), ["authorized@example.invalid"])


if __name__ == "__main__":
    unittest.main()
