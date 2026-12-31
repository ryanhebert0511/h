"""Pick a text file in this folder. Claude sums it up and saves the summary next to it."""
import os

import anthropic

names = sorted(n for n in os.listdir(".") if n.endswith((".txt", ".md")) and "-summary" not in n)
if not names:
    raise SystemExit("There are no .txt or .md files here yet.")
for number, name in enumerate(names, 1):
    print(number, name)
picked = input("Which number? ").strip()
if not picked.isdigit() or not 1 <= int(picked) <= len(names):
    raise SystemExit("That is not one of the numbers.")
name = names[int(picked) - 1]
with open(name, encoding="utf-8", errors="replace") as file:
    words = file.read()[:200000]

client = anthropic.Anthropic()
model = next(m.id for m in client.models.list() if "haiku" in m.id)
answer = client.messages.create(model=model, max_tokens=1500, messages=[{
    "role": "user", "content": "Sum this up in plain words, most important point first:\n\n" + words}])
summary = "".join(block.text for block in answer.content if block.type == "text")
target = os.path.splitext(name)[0] + "-summary.txt"
with open(target, "w", encoding="utf-8") as file:
    file.write(summary + "\n")
print("\n" + summary + "\n\nSaved as " + target)
