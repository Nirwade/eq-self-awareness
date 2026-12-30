from eq_layer import memory_summary as m
from eq_layer.llm import OllamaClient
STRICT = ("You shorten a list of notes a person wrote about themselves. Rewrite the notes as short sentences starting "
          "with 'I' or 'My', one for each separate fact, joining two only when they are about the same thing. Never "
          "connect facts that the notes do not connect. Never add a place, time, cause, feeling or relationship that "
          "no note states. Write only the sentences.")
G = [["My cousin Ravi works in Delhi.", "My friend Sara works in Delhi.", "I dislike long flights."],
     ["I started pottery in May.", "I made a blue bowl.", "My landlord is Tom."],
     ["My mother has a garden in Nashik.", "I water plants on Sundays.", "I am vegetarian."],
     ["I missed the train on Monday.", "I was late to the review on Monday.", "I bought new headphones."],
     ["I am learning German.", "My manager is moving to Berlin.", "I have a passport."],
     ["I sold my bike.", "I walk to the office now.", "My knee has been hurting."],
     ["I met Lena at a conference.", "Lena likes climbing.", "I signed up for a gym."],
     ["I adopted a cat called Miso.", "I changed flats in June.", "My sleep has been poor."]]
client = OllamaClient(temperature=0.0, num_predict=200)
for name, system in (("now", m.SYSTEM), ("strict", STRICT)):
    m.SYSTEM = system
    print("=== ", name)
    for i, notes in enumerate(G):
        print(i, "|", " / ".join(notes), "\n  ->", m.draft(client, notes).replace("\n", " "))
