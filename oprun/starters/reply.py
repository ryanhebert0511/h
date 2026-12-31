"""Paste a message you got. Claude writes three short replies to choose from."""
import anthropic

print("Paste the message, then press return on an empty line:")
lines = []
while True:
    line = input()
    if not line.strip() and lines:
        break
    if line.strip():
        lines.append(line)
aim = input("What do you want to get across? ")

client = anthropic.Anthropic()
model = next(m.id for m in client.models.list() if "haiku" in m.id)
answer = client.messages.create(
    model=model, max_tokens=800,
    system="Write three short replies the person could send: one warm, one brief, one firm. Number them. No comments.",
    messages=[{"role": "user", "content": "The message:\n%s\n\nWhat I want to say: %s" % ("\n".join(lines), aim)}])
print("\n" + "".join(block.text for block in answer.content if block.type == "text"))
