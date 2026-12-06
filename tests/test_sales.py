"""Your trades from the chat log: which accepted trade was a sale / purchase, storage, totals."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402
from shrimp import historydb, sales

HH = ('Hi, I would like to buy your Headhunter Leather Belt listed for 20 divine in Covens '
      '(stash tab "Sale"; position: left 5, top 3)')
OIL = "Hi, I'd like to buy your 10 Clear Oil for my 2 Chaos Orb in Covens."


def ln(clock, msg):
    return f"2026/12/05 {clock} 1 ab [INFO Client 1] {msg}"


def run(lines):
    out = []
    led = sales.Ledger(out.append)
    for x in lines:
        led.feed_line(x)
    return out


class Ledger(unittest.TestCase):
    def test_whisper_join_accept_is_a_sale(self):
        out = run([ln("13:00:00", "@From Buyer: " + HH), ln("13:01:00", ": Buyer has joined the area."),
                   ln("13:02:00", ": Trade accepted.")])
        self.assertEqual(len(out), 1)
        r = out[0]
        self.assertEqual((r["way"], r["item"], r["amount"], r["currency"], r["league"], r["unsure"]),
                         ("sold", "Headhunter Leather Belt", 20, "divine", "Covens", False))
        self.assertNotIn("name", r)                       # player names are not kept

    def test_no_sale_without_the_buyer_in_the_area_or_after_the_window(self):
        self.assertEqual(run([ln("13:00:00", "@From Buyer: " + HH), ln("13:02:00", ": Trade accepted.")]), [])
        self.assertEqual(run([ln("13:00:00", "@From Buyer: " + HH), ln("13:01:00", ": Buyer has joined the area."),
                              ln("13:01:30", ": Buyer has left the area."), ln("13:02:00", ": Trade accepted.")]), [])
        self.assertEqual(run([ln("13:00:00", "@From Buyer: " + HH), ln("13:01:00", ": Buyer has joined the area."),
                              ln("13:40:00", ": Trade accepted.")]), [])

    def test_cancelled_trade_is_nothing_and_the_whisper_stays_open(self):
        out = run([ln("13:00:00", "@From Buyer: " + HH), ln("13:01:00", ": Buyer has joined the area."),
                   ln("13:02:00", ": Trade cancelled."), ln("13:03:00", ": Trade accepted.")])
        self.assertEqual(len(out), 1)

    def test_one_whisper_one_trade(self):
        out = run([ln("13:00:00", "@From Buyer: " + HH), ln("13:01:00", ": Buyer has joined the area."),
                   ln("13:02:00", ": Trade accepted."), ln("13:03:00", ": Trade accepted.")])
        self.assertEqual(len(out), 1)

    def test_two_buyers_here_is_unsure(self):
        out = run([ln("13:00:00", "@From A: " + HH), ln("13:00:30", "@From B: " + OIL.replace("Clear", "Golden")),
                   ln("13:01:00", ": A has joined the area."), ln("13:01:10", ": B has joined the area."),
                   ln("13:02:00", ": Trade accepted.")])
        self.assertEqual(len(out), 1)
        self.assertTrue(out[0]["unsure"])
        self.assertEqual(out[0]["item"], "Golden Oil")            # the newest whisper

    def test_your_whisper_then_a_trade_is_a_purchase(self):
        out = run([ln("13:00:00", "@To Seller: " + OIL), ln("13:01:00", ": Trade accepted.")])
        self.assertEqual(len(out), 1)
        self.assertEqual((out[0]["way"], out[0]["item"], out[0]["count"], out[0]["amount"], out[0]["currency"]),
                         ("bought", "Clear Oil", 10, 2, "Chaos Orb"))

    def test_ordinary_chat_is_not_a_trade(self):
        self.assertEqual(run([ln("13:00:00", "@From Friend: hi"), ln("13:00:10", ": Friend has joined the area."),
                              ln("13:00:20", ": Trade accepted.")]), [])


class Backfill(unittest.TestCase):
    def test_reads_the_end_of_the_log(self):
        lines = [ln("12:00:00", "@From Old: " + HH), ln("12:00:10", ": Old has joined the area."),
                 ln("12:00:20", ": Trade accepted."), ln("13:00:00", "@From Buyer: " + OIL),
                 ln("13:00:10", ": Buyer has joined the area."), ln("13:00:20", ": Trade accepted.")]
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "Client.txt")
            with open(p, "w", encoding="utf-8", newline="\r\n") as f:
                f.write("\n".join(lines) + "\n")
            got = []
            self.assertEqual(sales.backfill(p, got.append), 2)
            tail = len("\r\n".join(lines[3:]).encode()) + 30          # only the last trade fits
            got2 = []
            self.assertEqual(sales.backfill(p, got2.append, max_bytes=tail), 1)
            self.assertEqual(got2[0]["item"], "Clear Oil")
            self.assertEqual(sales.backfill(os.path.join(d, "none.txt"), got.append), 0)


class Prices(unittest.TestCase):
    def test_whisper_prices_in_chaos(self):
        rates = {"divine": 200.0}
        names = {"Divine Orb": {"chaos": 200.0}, "Golden Oil": {"chaos": 5.0}}
        look = names.get
        self.assertEqual(sales.chaos_of(20, "divine", rates, look), 4000)
        self.assertEqual(sales.chaos_of(2, "Chaos Orb", rates, look), 2)
        self.assertEqual(sales.chaos_of(3, "Divine Orbs", rates, look), 600)
        self.assertIsNone(sales.chaos_of(3, "Mystery", rates, look))
        recs = [{"way": "sold", "amount": 20, "currency": "divine"}, {"way": "bought", "amount": 2, "currency": "Chaos Orb"},
                {"way": "sold", "amount": 1, "currency": "Mystery"}]
        s = sales.summary(recs, lambda a, c: sales.chaos_of(a, c, rates, look))
        self.assertEqual((s["sold"], s["bought"], s["sold_chaos"], s["bought_chaos"], s["unpriced"]), (2, 1, 4000, 2, 1))


class Store(unittest.TestCase):
    def test_same_trade_read_twice_is_kept_once(self):
        with tempfile.TemporaryDirectory() as d:
            db = historydb.HistoryDB(os.path.join(d, "h.sqlite"), now=lambda: 1_800_000_000)
            r = {"t": 1_799_990_000, "way": "sold", "item": "Headhunter Leather Belt", "count": None, "amount": 20,
                 "currency": "divine", "league": "Covens", "unsure": False}
            db.add_trade(r)
            db.add_trade(dict(r))
            db.add_trade(dict(r, t=1_700_000_000, league="Standard", unsure=True))
            self.assertEqual(len(db.trades()), 2)
            self.assertEqual(len(db.trades("Covens")), 1)
            self.assertEqual(len(db.trades(days=7)), 1)
            self.assertTrue(db.trades("Standard")[0]["unsure"])
            db.close()


if __name__ == "__main__":
    unittest.main()
