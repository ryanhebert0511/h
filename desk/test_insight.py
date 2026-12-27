"""Checks for insight.py. Every person and message here is made up."""
import datetime, json, os, random, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import insight as i, replydesk as rd
NOW = datetime.datetime(2026, 12, 27, 6, 0)                                     # a Sunday


def C(name, *ms, **k):
    return dict({"name": name, "messages": [rd._msg(*m) for m in ms], "numbers": [], "flags": [], "files": [], "same_name": False}, **k)


def plan(text, ts="2026-12-27T05:00", who="HER", *more):
    return i.find_plans(C("X", (who, text, ts), *more), NOW)


class T(unittest.TestCase):
    def test_days_and_times(self):
        for text, day, tm in (("Want to meet Tuesday at 6?", "2026-12-29", "18:00"), ("dinner tomorrow around 7:30", "2026-12-28", "19:30"), ("free tonight?", "2026-12-27", ""), ("coffee on Jan 3 at 10am", "2027-01-03", "10:00"),
                              ("how about 1/9 at noon", "2027-01-09", "12:00"), ("Let's get lunch next Wednesday", "2027-01-06", ""), ("brunch Sunday at 10?", "2026-12-27", "10:00"), ("New Year's Eve party Dec 31 at 9 PM", "2026-12-31", "21:00"),
                              ("I'm free Fri", "2027-01-01", ""), ("Drinks thurs @ 8", "2026-12-31", "20:00"), ("Tuesday at 10?", "2026-12-29", "10:00"), ("drinks Tuesday at 10?", "2026-12-29", "22:00"), ("see you Tuesday at 8", "2026-12-29", "20:00")):
            p = plan(text)
            self.assertEqual([(x["day"], x["time"]) for x in p], [(day, tm)], text)

    def test_not_plans(self):
        for text in ("I went dancing last Friday", "I used to work Saturdays at 6", "I have 2 kids and 7 grandkids", "My son is 24/7 trouble", "I sat at 5 tables", "Friday", "She may 10 out of 10 cook", "I was at the game on Saturday", "The sun was out", "I wed him in 1999",
                     "I like walking", "Call me when you can", "It was 85 and sunny today", "x" * 700 + " meet Friday at 7"):
            self.assertEqual(plan(text), [], text)

    def test_agreed_off_and_merged(self):
        p = plan("Want to get coffee Tuesday?", "2026-12-26T09:00", "ME", ("HER", "Sure! What time?", "2026-12-26T10:00"), ("ME", "Tuesday at 10?", "2026-12-26T11:00"), ("HER", "Perfect", "2026-12-26T12:00"))
        self.assertEqual([(x["day"], x["time"], x["state"]) for x in p], [("2026-12-29", "10:00", "agreed")])
        p = plan("Dinner Friday at 7?", "2026-12-26T09:00", "ME", ("HER", "I can't Friday, have to work", "2026-12-26T10:00"))
        self.assertEqual([x["state"] for x in p][0], "off")
        self.assertTrue(plan("Dinner Friday at 7?", "2026-12-01T09:00")[0]["past"])

    def test_no_time_on_the_line(self):
        p = plan("Dinner Friday at 7?", "")
        self.assertEqual((p[0]["day"], p[0]["time"], p[0]["past"]), ("", "19:00", False))

    def test_stage_and_next(self):
        rows = i.board([C("Num", ("HER", "Text me 225-555-0142", "2026-12-26T09:00")), C("Ask", ("HER", "Do you fish?", "2026-12-24T09:00")), C("Old", ("HER", "hi", "2026-11-01T09:00")), C("New", ("ME", "Is that your dog?", "2026-12-26T09:00")),
                        C("Two", ("HER", "ok", "2026-12-10T08:00"), ("ME", "hey", "2026-12-11T08:00"), ("ME", "still there", "2026-12-15T08:00")), C("Day", ("HER", "Are you free Tuesday at 6?", "2026-12-27T05:00")),
                        C("Scam", ("HER", "Hello dear, add me on Telegram", "2026-12-26T09:00")), C("Shut", ("HER", "hi", "2026-12-26T09:00"), status="closed"), C("Side", ("?", "hello", "")), C("Empty")], NOW)
        got = {r["name"]: (r["stage"], r["next"]["do"]) for r in rows}
        self.assertEqual(got["Num"], ("number", "Save her number")); self.assertEqual(got["Ask"], ("talking", "Answer her question")); self.assertEqual(got["Old"][0], "quiet"); self.assertIn("a while", got["Old"][1])
        self.assertEqual(got["New"], ("new", "Wait")); self.assertEqual(got["Two"][1], "Let it rest"); self.assertEqual(got["Day"], ("plan", "Answer about Tuesday")); self.assertEqual(got["Scam"][0], "stop"); self.assertEqual(got["Shut"][0], "closed")
        self.assertEqual(got["Side"][1], "Say who sent the last line"); self.assertEqual([r["name"] for r in rows][:3], ["Day", "Num", "Ask"])

    def test_stats(self):
        s = i.stats([C("A", ("ME", "Is that your dog?", "2026-12-20T09:00"), ("HER", "Yes", "2026-12-20T11:00"), ("HER", "Do you have one?", "2026-12-20T11:01"), ("ME", "I do", "2026-12-20T15:01")), C("B", ("?", "x", "2026-12-21T01:00"), ("HER", "date only", "2026-12-21"))], NOW)
        self.assertEqual((s["totals"]["her"], s["totals"]["me"], s["totals"]["side_unknown"]), (3, 2, 1)); self.assertEqual(s["her_reply_hours"], 2.0); self.assertAlmostEqual(s["my_reply_hours"], 4.0, places=1)
        self.assertEqual(sum(sum(r) for r in s["heat"]), 2); self.assertEqual(s["busiest"], {"day": "Sunday", "hour": 11, "count": 2}); self.assertEqual(len(s["weeks"]), 12); self.assertEqual(sum(w["her"] + w["me"] for w in s["weeks"]), 5)
        e = i.stats([], NOW); self.assertIsNone(e["busiest"]); self.assertIsNone(e["my_questions"]); self.assertIn("0 chats", i.report_stats(e)); self.assertIn("They write most", i.report_stats(s))

    def test_tone(self):
        r = {x["name"]: x["ok"] for x in i.tone("I like my truck. I love it. I REALLY do!! Me too \U0001F600")["rows"]}
        self.assertEqual(r, {"Length": True, "One question": False, "About her": False, "Easy to read": True, "Calm": False, "No emoji": False})
        self.assertFalse(any(x["ok"] for x in i.tone("")["rows"])); self.assertFalse(i.tone("x" * 60, 50)["rows"][-1]["ok"])

    def test_openers_after_some_are_used(self):
        """Using a few lines takes away those lines only, not every line with a few letters in common."""
        one = [x["text"] for x in i.opener("two dogs, crawfish", many=5)]
        two = [x["text"] for x in i.opener("two dogs, crawfish", used=one, many=5)]
        self.assertEqual((len(one), len(two)), (5, 5))
        self.assertFalse(set(one) & set(two))
        self.assertNotIn("Who trained who, you or the dog?", [x["text"] for x in i.opener("dog", used=["who trained who... you, or the dog??"], many=99)])
        self.assertGreater(len(i.opener("dog", used=["Gumbo with or without potato salad?"], many=99)), 9)

    def test_openers(self):
        self.assertEqual({x["label"] for x in i.opener("Two DOGS and a crawfish boil", many=6)}, {"Your dog", "Crawfish"})
        self.assertTrue(all(x["label"] == "Works for anybody" for x in i.opener("")))
        for x in i.opener("dog cat fish cook lsu music beach travel garden boat truck book hike gym coffee work family church parade horse porch", many=99):
            self.assertLessEqual(len(x["text"]), 50); self.assertNotRegex(x["text"], r"[\u2013\u2014]|\b(lol|haha|y'all)\b"); self.assertEqual(x["text"].count("?"), 1)
            self.assertFalse([n for n in rd.check(x["text"]) if n["level"] in ("fix", "stop")], x["text"])
        self.assertEqual(len({x["text"] for x in i.opener("", many=99)}), len(i.opener("", many=99)))

    def test_calendar(self):
        t = i.ics("Coffee; with a friend, 10", "2026-12-29T10:00", 45, "line one\nline two " + "word " * 40, "Baton Rouge", 30, datetime.datetime(2026, 12, 27))
        self.assertIn("SUMMARY:Coffee\\; with a friend\\, 10\r\n", t); self.assertIn("DTEND:20261229T104500\r\n", t); self.assertIn("TRIGGER:-PT30M", t); self.assertTrue(all(len(x.encode()) <= 75 for x in t.split("\r\n"))); self.assertTrue(t.endswith("END:VCALENDAR\r\n"))
        self.assertEqual(i.ics("x", "nonsense"), ""); self.assertIn("\u00e9" * 5, i.ics("\u00e9" * 80, "2026-12-29T10:00"))

    def test_search(self):
        cs = [C("A", ("HER", "I love my boat", "2026-12-01T09:00"), ("ME", "What boat?", "2026-12-02T09:00")), C("B", ("HER", "No boats here", ""))]
        self.assertEqual([x["text"] for x in i.search(cs, "boat")], ["What boat?", "I love my boat", "No boats here"]); self.assertEqual([x["text"] for x in i.search(cs, "LOVE boat")], ["I love my boat"]); self.assertEqual(i.search(cs, "  "), [])

    def test_never_falls_over(self):
        r = random.Random(5); bits = ["Friday", "at 7", "13/45", "Feb 30", "jun 31 at 9", "noon", "\u0000", "\U0001F600", "tomorrow", "meet", "12:75", "@", "yes", "no", "", "Dec 99", "at 0", "2026", "?", "sat", "Sun"]
        for _ in range(3000):
            c = C("Z", *[(r.choice(["HER", "ME", "?"]), " ".join(r.choice(bits) for _ in range(r.randint(0, 7))), r.choice(["", "2026-12-26T09:00", "2024-02-29T23:59", "bad", "2026-12-31"])) for _ in range(r.randint(0, 6))])
            json.dumps([i.board([c], NOW), i.stats([c], NOW), i.search([c], "friday")]); [i.tone(m["text"], 50) for m in c["messages"]]


if __name__ == "__main__":
    unittest.main()
