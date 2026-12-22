"""A second, larger set of made-up lines, none of them in the first set."""
import random
r = random.Random(77)
NAMES = "Leigh Ann|Illyana|Lily|Billie Jo|Lil|Jill|Kellie|Ollie|Isla|Ali|Eli|Zoë|Renée|Chloé|O'Brien|D'Lynn|McKenzie|LaToya|DeAnn|Mary Kate|Jo|Bo Lynn|Tiffany|Raelynn|Cherie|Monique|Simone|Yolanda|Queenie|Xena|Wilhelmina|Annalise|Beth-Ann|Shelly B|Kim T|Amy Lou|Nell|Ivy|Ida|Inez|Iris|Ingrid|Lola|Lorelei|Hallie|Cecile|Aimee|Noelle|Odile|Vivian".split("|")
def num():
    a, b, c = r.choice(["225", "504", "985", "337", "318", "601", "228"]), "555", "01%02d" % r.randrange(0, 100)
    return r.choice(["%s-%s-%s", "(%s) %s-%s", "%s.%s.%s", "%s %s %s", "%s%s%s", "1-%s-%s-%s", "+1 %s %s %s"]) % (a, b, c)
who = ["my sister", "Bill", "my uncle Al", "Lil", "the kids", "my cousin Jill", "Isla", "my boss", "Ali", "mom"]
does = ["will be there at %d" % n for n in (5, 6, 11, 12)] + ["is ill today", "still lives in Slidell", "loves the I-12 traffic", "called me at 1:11", "made 11 pies", "fell asleep on the couch", "lost 15 lbs", "turned 81", "is in lllinois".replace("lll", "Ill"), "won't quit calling"]
L = []
for _ in range(120): L.append("%s %s" % (r.choice(who).capitalize() if r.random() < .5 else "I think " + r.choice(who), r.choice(does)))
L += ["I'll be off at %d:%02d" % (r.randrange(1, 12), r.choice([0, 15, 30, 45])) for _ in range(20)]
L += ["It'll cost $%d or so" % r.choice([5, 10, 15, 18, 50, 100, 150, 1100]) for _ in range(15)]
L += ["I'm in room %d%s" % (r.randrange(100, 900), r.choice("BGSI")) for _ in range(12)]
L += ["I live off %s near exit %d" % (r.choice(["I-10", "I-12", "I-49", "I-55", "Hwy 61", "LA 1", "US 190"]), r.randrange(1, 170)) for _ in range(20)]
L += ["Ok ok ok", "lol", "Lol ok", "Ill call you later", "I'll call you later", "Well well well", "Hell yes", "Tell all", "Bless it", "Geaux Tigers!!", "Who dat", "Cher bebe", "Pass by the house", "Making groceries", "It's 1 in a million", "0 plans tonight", "O well", "Go get 'em", "Rock 'n' roll", "Y'all come eat", "Aint no way", "Its all good", "Ugh", "Hmm...", "Wait, what?!", "Really??", "No. Just no.", "K", "Kk", "Idk", "Idc", "Ily", "Ilysm", "TTYL", "BRB", "IKR", "NVM", "Tbh I'd rather stay in", "St. Francisville", "Ponchatoula", "Thibodaux", "Plaquemine", "Tchoupitoulas St", "Atchafalaya", "Natchitoches", "Opelousas", "Boudreaux's place", "Mrs. LeBlanc", "Dr. Arceneaux at 9", "B&B in Natchez", "R&B or country?", "50/50", "24/7", "9 to 5", "A+ joke", "#1 fan", "2nd line parade", "3rd time this week", "21st birthday", "4x4 truck", "7th ward", "10-4", "It was 5 to 1", "Size 8 1/2 shoe", "Half past 8", "5'4\" on a good day", "98.6 so no fever", "100% serious", "I'd say 8/10", "Me too \U0001F602", "Love it \u2764\uFE0F", "Goodnight \U0001F634", "\U0001F44D", "\U0001F602\U0001F602", "So cute \U0001F436\U0001F43E"]
L += ["Text me at " + num() for _ in range(25)] + [num() for _ in range(30)] + ["my cell is %s call anytime" % num() for _ in range(15)] + ["it's %s, what's yours?" % num() for _ in range(10)]
D = ["Today", "Yesterday", "Today at 9:15 AM", "Mon 7:02 PM", "Sat 11:11 AM", "Dec 1, 2026 at 1:10 PM", "Nov 11, 2026 at 11:11 PM", "Yesterday 12:01 AM", "Oct 10, 2026 at 10:10 AM"]
P = ["You: I'll be there", "I'm still up", "Ill call you", "You: lol", "Is it Friday yet?", "Illinois, but I live here now", "You: " + num(), num(), "Hello, how are you doing this fine evening", "You sent a photo.", "Sent a sticker.", "All is well", "It is what it is", "1 kid and 11 cousins", "Will do", "Lily said hi", "Hi!", "?", "You: Ok", "Are you still there? I was", "\U0001F602", "You: \u2764\uFE0F", "Thanks \U0001F60A", "I go to St. Aloysius", "10 or 11 works", "You: See you at 11:11"]
W = ["7:11 PM", "11:11 AM", "1:01 AM", "10:10 PM", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun", "Dec 1", "Dec 11", "Nov 11", "Oct 31", "Jan 1, 2025", "Jul 11, 2025", "Jun 30, 2025", "Aug 8, 2025"]
