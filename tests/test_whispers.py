"""Trade companion: Client.txt lines, trade whispers, the log tail, open trades and macro expansion."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402
from shrimp import whispers as W

P = "2026/12/05 13:22:11 123456789 cff94598 [INFO Client 12345] "
BUY = ('Hi, I would like to buy your Headhunter Leather Belt listed for 20 divine in Covens '
       '(stash tab "Sale"; position: left 5, top 3)')
BULK = "Hi, I'd like to buy your 150 Chaos Orb for my 1 Divine Orb in Covens."


class Lines(unittest.TestCase):
    def test_incoming_trade_whisper_with_guild(self):
        e = W.parse_line(P + "@From <SHRMP> Buyer_One: " + BUY + "\n")
        self.assertEqual((e["kind"], e["name"]), ("from", "Buyer_One"))
        self.assertEqual(e["trade"], {"item": "Headhunter Leather Belt", "amount": 20.0, "currency": "divine",
                                      "league": "Covens", "tab": "Sale", "left": 5, "top": 3, "count": None,
                                      "note": ""})

    def test_outgoing_and_bulk(self):
        e = W.parse_line(P + "@To Seller: " + BULK)
        self.assertEqual((e["kind"], e["name"]), ("to", "Seller"))
        self.assertEqual((e["trade"]["count"], e["trade"]["item"], e["trade"]["amount"], e["trade"]["currency"]),
                         (150.0, "Chaos Orb", 1.0, "Divine Orb"))

    def test_trade_without_price_and_with_a_note(self):
        t = W.parse_trade('Hi, I would like to buy your Tabula Rasa Simple Robe in Covens (stash tab "x"; '
                          'position: left 1, top 2) offer 5c?')
        self.assertIsNone(t["amount"])
        self.assertEqual((t["item"], t["note"]), ("Tabula Rasa Simple Robe", "offer 5c?"))

    def test_plain_chat_is_a_whisper_without_trade(self):
        e = W.parse_line(P + "@From Friend: wanna map?")
        self.assertEqual((e["kind"], e["trade"]), ("from", None))

    def test_area_and_trade_state(self):
        self.assertEqual(W.parse_line(P + ": Buyer_One has joined the area.")["kind"], "joined")
        self.assertEqual(W.parse_line(P + ": Buyer_One has left the area.")["name"], "Buyer_One")
        self.assertEqual(W.parse_line(P + ": Trade accepted.")["kind"], "accepted")

    def test_other_lines_are_ignored(self):
        self.assertIsNone(W.parse_line("2026/11/29 02:37:58 ***** LOG FILE OPENING *****"))
        self.assertIsNone(W.parse_line(P + "Hardware SHA-256 disabled"))
        self.assertIsNone(W.parse_line(P + "#Global: someone@From: fake"))


class FindLog(unittest.TestCase):
    def test_order_override_game_folder_candidates(self):
        have = {r"C:\Game\logs\Client.txt", "D:/cand.txt", "E:/mine.txt"}
        ex = have.__contains__
        self.assertEqual(W.find_log("E:/mine.txt", None, (), ex), "E:/mine.txt")
        self.assertIsNone(W.find_log("E:/missing.txt", r"C:\Game\PathOfExile.exe", ("D:/cand.txt",), ex))
        self.assertEqual(W.find_log("", r"C:\Game\PathOfExile.exe", ("D:/cand.txt",), lambda p: p.replace("/", "\\") in
                                    {r"C:\Game\logs\Client.txt"} or p in have), os.path.join(r"C:\Game", "logs", "Client.txt"))
        self.assertEqual(W.find_log("", None, ("X:/no.txt", "D:/cand.txt"), ex), "D:/cand.txt")
        self.assertIsNone(W.find_log("", None, ("X:/no.txt",), ex))


class Tail(unittest.TestCase):
    def test_starts_at_end_reads_new_lines_and_partial_ones(self):
        p = os.path.join(tempfile.mkdtemp(), "Client.txt")
        with open(p, "w", encoding="utf-8") as f:
            f.write("old line\n")
        got = []
        t = W.LogTail(p, got.append)
        self.assertEqual(t.poll(), 0)                     # the past is not replayed
        with open(p, "a", encoding="utf-8") as f:
            f.write("new one\nhalf")
        self.assertEqual(t.poll(), 1)
        with open(p, "a", encoding="utf-8") as f:
            f.write(" done\n")
        t.poll()
        self.assertEqual(got, ["new one", "half done"])

    def test_truncated_file_starts_again(self):
        p = os.path.join(tempfile.mkdtemp(), "Client.txt")
        with open(p, "w", encoding="utf-8") as f:
            f.write("a long old line that will vanish\n")
        got = []
        t = W.LogTail(p, got.append)
        t.poll()
        with open(p, "w", encoding="utf-8") as f:
            f.write("fresh\n")
        t.poll()
        self.assertEqual(got, ["fresh"])

    def test_missing_file_is_quiet(self):
        self.assertEqual(W.LogTail(os.path.join(tempfile.gettempdir(), "nope", "Client.txt"), print).poll(), 0)


class OpenTrades(unittest.TestCase):
    def setUp(self):
        self.now = [1000.0]
        self.changes = []
        self.c = W.Companion(on_change=lambda: self.changes.append(1), clock=lambda: self.now[0])

    def test_trades_arrive_newest_first_and_mark_arrival(self):
        self.c.feed(P + "@From Buyer_One: " + BUY)
        self.c.feed(P + "@To Seller: " + BULK)
        self.assertEqual([(t["way"], t["name"]) for t in self.c.snapshot()], [("out", "Seller"), ("in", "Buyer_One")])
        self.c.feed(P + ": Buyer_One has joined the area.")
        self.assertTrue(self.c.snapshot()[1]["here"])
        self.c.feed(P + ": Buyer_One has left the area.")
        self.assertFalse(self.c.snapshot()[1]["here"])
        self.assertEqual(len(self.changes), 4)

    def test_repeated_whisper_refreshes_the_card(self):
        self.c.feed(P + "@From Buyer_One: " + BUY)
        self.c.feed(P + "@From Buyer_One: " + BUY)
        trades = self.c.snapshot()
        self.assertEqual((len(trades), trades[0]["repeats"]), (1, 2))

    def test_last_whisper_dismiss_expiry_and_limit(self):
        self.c.feed(P + "@From Friend: hi")
        self.assertEqual(self.c.last_whisper, "Friend")
        self.assertEqual(self.c.snapshot(), [])                    # not a trade: no card
        for i in range(10):
            self.c.feed(P + f"@From B{i}: " + BUY)
        self.assertEqual(len(self.c.snapshot()), W.Companion.MAX)
        self.c.dismiss(self.c.snapshot()[0]["id"])
        self.assertEqual(len(self.c.snapshot()), W.Companion.MAX - 1)
        self.now[0] += W.Companion.EXPIRE + 1
        self.c.handle({"kind": "tick"})
        self.assertEqual(self.c.snapshot(), [])


class Macros(unittest.TestCase):
    def test_expand_and_split(self):
        c = W.Companion()
        self.assertIsNone(W.expand("/invite {last}", c))           # nobody yet: send nothing
        c.feed(P + "@From Friend: hi")
        self.assertEqual(W.expand("/invite {last}", c), "/invite Friend")
        self.assertEqual(W.expand("@{name} ty", c, "Buyer"), "@Buyer ty")
        self.assertIsNone(W.expand("@{name} ty", c, None))
        self.assertEqual(W.expand("/dnd"), "/dnd")
        self.assertEqual(W.commands("@{name} ty | /kick {name}"), ["@{name} ty | /kick {name}"])   # never chained
        self.assertEqual(W.commands(""), [])


if __name__ == "__main__":
    unittest.main()
