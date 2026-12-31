"""Send one email with Resend. It shows you the whole email and asks before it sends."""
import json
import os
import urllib.error
import urllib.request

# onboarding@resend.dev can only write to your own address. Use your own domain once Resend has checked it.
sender = input("From (return for onboarding@resend.dev): ").strip() or "onboarding@resend.dev"
to = input("To: ").strip()
subject = input("Subject: ").strip()
print("Message, then an empty line:")
lines = []
while True:
    line = input()
    if not line:
        break
    lines.append(line)
print("\nFrom: %s\nTo: %s\nSubject: %s\n\n%s\n" % (sender, to, subject, "\n".join(lines)))
if input("Send it? (y or n) ").strip().lower() != "y":
    raise SystemExit("Not sent.")
request = urllib.request.Request(
    "https://api.resend.com/emails", method="POST",
    data=json.dumps({"from": sender, "to": [to], "subject": subject, "text": "\n".join(lines)}).encode(),
    headers={"Authorization": "Bearer " + os.environ["RESEND_API_KEY"], "Content-Type": "application/json",
             "User-Agent": "oprun-email/1"})
try:
    with urllib.request.urlopen(request, timeout=30) as reply:
        print("Sent. Resend's number for it:", json.load(reply)["id"])
except urllib.error.HTTPError as error:
    print("Not sent. Resend said:", error.read().decode("utf-8", "replace")[:300])
