import unittest

from bot import API, GiftBattle, handle


def event(uid, text, mid):
    return {
        "message": {
            "chat": {"type": "private", "id": uid},
            "from": {"id": uid},
            "message_id": mid,
            "text": text,
        }
    }


class AdapterTests(unittest.TestCase):
    def test_messages(self):
        g = GiftBattle(":memory:")
        self.addCleanup(g.db.close)
        for uid in [1, 2]:
            g.credit_confirmed(uid, 70, str(uid))
        handle(g, event(1, "/battle 20", 1))
        reply = handle(g, event(2, "/join 1", 1))
        self.assertEqual([r[0] for r in reply], [2, 1])
        self.assertEqual(reply, handle(g, event(2, "/join 1", 1)))
        self.assertEqual(sorted([g.balance(1), g.balance(2)]), [50, 90])
        handle(g, event(2, "/credit 5000", 2))
        self.assertEqual(g.balance(1) + g.balance(2), 140)
        self.assertEqual(handle(g, {"message": {"chat": {"type": "group"}}}), [])

    def test_host(self):
        for url in ["http://example.org", "https://api.telegram.org", "https://telegram.org./"]:
            with self.assertRaises(ValueError):
                API(url, "test")
