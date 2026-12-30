from eq_layer.llm import OllamaClient
SYSTEM = ("You tidy a person's own notes into one note. Keep every fact and add nothing: no place, time, cause, "
          "feeling, plan or link between facts that the notes do not state. Write in the first person, in plain short "
          "sentences. Keep every name. Reply with the note only.")
EXAMPLE = [{"role": "user", "content": "Notes:\n- My aunt Rosa bakes bread.\n- I moved in April.\n- My aunt Rosa sells the bread."},
           {"role": "assistant", "content": "My aunt Rosa bakes bread and sells it. I moved in April."}]
G = [["My uncle Dev runs a shop.", "My neighbour Ana runs a shop.", "I am afraid of dogs."],
     ["I began yoga in July.", "I wrote a short story.", "My dentist is Dr. Rao."],
     ["My father keeps bees in Satara.", "I cook on Saturdays.", "I do not drink alcohol."],
     ["I lost my keys on Friday.", "I missed the call on Friday.", "I ordered a new chair."],
     ["I am saving money.", "My flatmate is going to Japan.", "I own a camera."],
     ["I gave away my piano.", "I take the bus now.", "My shoulder is stiff."],
     ["I met Omar at a wedding.", "Omar paints.", "I joined a library."],
     ["I planted a lemon tree.", "I got a new phone in May.", "I have been working late."]]
client = OllamaClient(temperature=0.0, num_predict=200)
for i, notes in enumerate(G):
    msg = {"role": "user", "content": "Notes:\n" + "\n".join(f"- {t}" for t in notes)}
    print(i, "|", " / ".join(notes), "\n  ->", client.chat([*EXAMPLE, msg], system=SYSTEM).text.strip().replace("\n", " "))
