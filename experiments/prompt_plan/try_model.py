from eq_layer import prompt
from eq_layer.llm import OllamaClient
from eq_safety.output import OutputRules
from eq_self import SelfAwarenessPipeline
client, rules, pipe = OllamaClient(), OutputRules(), SelfAwarenessPipeline()
for text in ["I feel extremely stressed and totally overwhelmed, the report is due tomorrow",
             "I feel really anxious about the interview on Friday", "I am so angry that my train was cancelled again",
             "I feel very sad, my plant died", "I am thrilled, I got the offer and want to say yes to everything",
             "How do I make a simple tomato soup?", "Explain what a database index is", "the deadline and pressure are heavy"]:
    plan = pipe.run(text).plan
    draft = client.chat([{"role": "user", "content": text}], system=prompt.fragment(plan)).text.strip()
    out = prompt.reply(client, [{"role": "user", "content": text}], plan, rules)
    print(f"{text!r}\n  plan {plan.tone}/{plan.max_words} check-in={plan.check_in_first}: first draft {prompt.words(draft)} words; shown {prompt.words(out.text)} words, {out.action}\n  {out.text[:400]!r}")
