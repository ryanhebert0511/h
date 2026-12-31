"""Ask Claude one question and print the answer as it comes."""
import anthropic

client = anthropic.Anthropic()
model = next(m.id for m in client.models.list() if "haiku" in m.id)  # the newest low-cost model
question = input("Your question: ")
with client.messages.stream(model=model, max_tokens=2000,
                            messages=[{"role": "user", "content": question}]) as stream:
    for text in stream.text_stream:
        print(text, end="", flush=True)
print()
