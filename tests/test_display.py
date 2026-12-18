"""Display-PC: Schlüssel und Verteilung des Zustands."""
import asyncio
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app import display  # noqa: E402


class KeyTests(unittest.TestCase):
    def test_key_format(self):
        k = display.new_key()
        self.assertTrue(k.startswith(display.KEY_PREFIX))
        self.assertGreater(len(k), 30)
        self.assertNotEqual(k, display.new_key())

    def test_rejects_garbage_without_db(self):
        self.assertIsNone(display.find_by_key(None))
        self.assertIsNone(display.find_by_key("falsch"))
        self.assertIsNone(display.find_by_key("bfd_" + "x" * 200))


class HubTests(unittest.TestCase):
    def test_publish_reaches_subscriber(self):
        hub = display.Hub()

        async def run():
            q = hub.subscribe(7)
            self.assertTrue(hub.online(7))
            hub.publish(7, {"mode": "video", "videos": [{"id": 3}]})
            kind, st = await asyncio.wait_for(q.get(), 1)
            self.assertEqual(kind, "state")
            self.assertEqual(hub.video_ids(7), {3})
            hub.kick(7)
            kind, _ = await asyncio.wait_for(q.get(), 1)
            self.assertEqual(kind, "revoked")
            hub.unsubscribe(7, q)
            self.assertFalse(hub.online(7))
            self.assertEqual(hub.state(7)["mode"], "idle")

        asyncio.run(run())

    def test_slow_subscriber_drops_old_states(self):
        hub = display.Hub()

        async def run():
            q = hub.subscribe(1)
            for i in range(50):
                hub.publish(1, {"mode": "video", "videos": [{"id": i}]})
            await asyncio.sleep(0.05)
            self.assertLessEqual(q.qsize(), 20)
            items = [q.get_nowait() for _ in range(q.qsize())]
            self.assertEqual(items[-1][1]["videos"][0]["id"], 49)

        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
