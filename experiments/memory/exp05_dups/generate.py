"""Write the labelled pairs for EXP-05. Labels come from how each pair is built (see PLAN.md).

Each family: three wordings of one fact, six values that cannot be mistaken for each other, two sentences
that look alike but mean something else, one general statement of the fact (in GENERAL), and two sentences saying the fact has since changed.
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


GENERAL = {'pet': 'I have a dog.',
           'office_day': 'I go to the office one day a week.',
           'allergy': 'I have an allergy.',
           'instrument': 'I am learning to play an instrument.',
           'commute': 'I commute to work.',
           'diet': 'I follow a particular diet.',
           'exam': 'I have an exam.',
           'sister_city': 'I have a sister.',
           'run': 'I run every week.',
           'boss': 'I have a manager.',
           'drink': 'I have a drink every morning.',
           'car': 'I have a car.',
           'class': 'I go to a yoga class.',
           'home': 'I have a home.',
           'job': 'I have a job.',
           'language': 'I am learning a language.',
           'marathon': 'I am training for a marathon.',
           'medicine': 'I take medicine.',
           'school': 'My daughter starts school this year.',
           'gym': 'I go to the gym.',
           'project': 'I am building something at home.',
           'fear': 'I have a fear.',
           'volunteer': 'I do voluntary work.',
           'phone': 'I use a mobile phone.',
           'sport': 'I play a sport at weekends.',
           'saving': 'I am saving money.',
           'sleep': 'I go to bed at a regular time.',
           'coach': 'I have a swimming coach.',
           'novel': 'I am writing a novel.',
           'meeting': 'I have a team meeting every week.',
           'food': 'I have a favourite food.',
           'tax': 'I need to file my taxes.',
           'surgery': 'I am due to have surgery.',
           'flat': 'I live in a flat.',
           'goal_read': 'I want to read more books.',
           'plant': 'I grow plants on my balcony.',
           'bank': 'I have a bank account.',
           'course': 'I am taking a course.'}


def fam(name, say, values, other, update):
    return {"name": name, "say": say.split("|"), "values": values.split("|"), "other": other.split("|"),
            "update": update.split("|")}


VAL = [
    fam("pet", "I have a dog called {v}.|My dog's name is {v}.|{v} is my dog.",
        "Bruno|Pepper|Ziggy|Mango|Koda|Waffles",
        "My neighbour has a dog called {v}.|I have a cat called {v}.",
        "My dog {v} died last month.|We gave our dog {v} to my cousin, so I no longer have a dog."),
    fam("office_day", "I go to the office every {v}.|{v} is my office day each week.|Each week I work from the office on {v}.",
        "Monday|Tuesday|Wednesday|Thursday|Friday|Saturday",
        "I never go to the office on {v}.|My manager goes to the office every {v}.",
        "I used to go to the office on {v}, but now I work fully from home.|From next month my office day is no longer {v}."),
    fam("allergy", "I am allergic to {v}.|I have an allergy to {v}.|I react allergically to {v}.",
        "peanuts|shellfish|penicillin|latex|sesame|eggs",
        "I am not allergic to {v}.|My son is allergic to {v}.",
        "I have outgrown my allergy to {v}.|The doctor tested me again and I am no longer allergic to {v}."),
    fam("instrument", "I am learning to play the {v}.|I am learning how to play the {v}.|Learning to play the {v} is something I am doing.",
        "piano|violin|drums|flute|cello|guitar",
        "I want to sell my old {v}.|My daughter is learning to play the {v}.",
        "I stopped taking {v} lessons.|I have given up learning the {v}."),
    fam("commute", "I commute by {v}.|I get to work by {v}.|My way to work is by {v}.",
        "train|bus|bicycle|car|ferry|tram",
        "I went on holiday by {v}.|I hate commuting by {v}, so I never do it.",
        "I no longer commute by {v}; I walk now.|Since moving house I stopped taking the {v} to work."),
    fam("diet", "I follow a {v} diet.|My diet is {v}.|The diet I follow is {v}.",
        "vegan|keto|gluten-free|vegetarian|halal|low-salt",
        "I do not follow a {v} diet.|My flatmate follows a {v} diet.",
        "I gave up the {v} diet.|I used to eat {v}, but not any more."),
    fam("exam", "My exam is in {v}.|I sit my exam in {v}.|My exam takes place in {v}.",
        "January|March|May|July|September|November",
        "My brother's exam is in {v}.|I passed an exam in {v} last year.",
        "My exam has been moved, it is no longer in {v}.|I cancelled the exam I had booked for {v}."),
    fam("sister_city", "My sister lives in {v}.|{v} is where my sister lives.|My sister's home is in {v}.",
        "Lisbon|Oslo|Nairobi|Toronto|Osaka|Perth",
        "I live in {v}.|My sister is visiting {v} on holiday.",
        "My sister has moved away from {v}.|My sister used to live in {v} but has left."),
    fam("run", "I run {v} times a week.|Each week I go running {v} times.|I go for a run {v} times every week.",
        "two|three|four|five|six|seven",
        "I swim {v} times a week.|I want to run {v} times a week but have not started.",
        "I stopped running {v} times a week after hurting my knee.|I no longer run at all, though I used to go {v} times a week."),
    fam("boss", "My manager is called {v}.|{v} is my manager.|I report to {v} at work.",
        "Elena|Rahul|Tomas|Aiko|Farid|Grace",
        "My teammate is called {v}.|{v} used to be my manager at my previous job.",
        "{v} left the company, so I have a new manager.|I moved teams and no longer report to {v}."),
    fam("drink", "I drink {v} every morning.|Every single morning I drink {v}.|My drink every morning is {v}.",
        "black coffee|green tea|orange juice|hot chocolate|warm lemon water|a protein shake",
        "I drink {v} every evening.|I cannot stand {v} in the morning.",
        "I have quit drinking {v}.|I switched away from {v} in the mornings."),
    fam("car", "My car is {v}.|The colour of my car is {v}.|The car I have is {v}.",
        "red|blue|silver|black|green|white",
        "My partner drives a {v} car.|I am thinking of buying a {v} car.",
        "I sold my {v} car.|I had my car repainted, so it is not {v} any more."),
    fam("class", "I have a yoga class at {v}.|My yoga class starts at {v}.|I do yoga in a class at {v}.",
        "6 am|7 am|noon|5 pm|7 pm|9 pm",
        "I teach a yoga class at {v}.|I have a spin class at {v}.",
        "My yoga class is no longer at {v}.|I dropped the {v} yoga class."),
]

TEST = [
    fam("home", "I live in {v}.|My home is in {v}.|I have my home in {v}.",
        "Berlin|Pune|Austin|Cusco|Tallinn|Accra",
        "I was born in {v}.|My parents live in {v}.",
        "I have moved out of {v}.|I used to live in {v}, but not any more."),
    fam("job", "I work as a {v}.|My job is being a {v}.|I am employed as a {v}.",
        "nurse|teacher|plumber|translator|chef|pharmacist",
        "I want to become a {v}.|My husband works as a {v}.",
        "I quit my job as a {v}.|I was a {v} until last spring, when I changed career."),
    fam("language", "I am learning {v}.|I have been studying {v}.|I am working on learning {v}.",
        "Spanish|Japanese|German|Arabic|Swahili|Korean",
        "I already speak {v} fluently.|My friend is learning {v}.",
        "I have stopped learning {v}.|I finished my {v} course and do not study it any more."),
    fam("marathon", "I am training for the {v} marathon.|My goal is to run the {v} marathon, and I am training for it.|I am preparing to run the marathon in {v}.",
        "London|Tokyo|Chicago|Boston|Valencia|Sydney",
        "I watched the {v} marathon on television.|I ran the {v} marathon two years ago.",
        "I pulled out of the {v} marathon.|I have finished the {v} marathon, so my training is over."),
    fam("medicine", "I take medicine for {v}.|I am on medication for my {v}.|I take medication to treat my {v}.",
        "asthma|migraine|high blood pressure|eczema|anxiety|diabetes",
        "My mother takes medicine for {v}.|I do not take anything for {v}.",
        "My doctor took me off the {v} medication.|I no longer need medicine for {v}."),
    fam("school", "My daughter starts school in {v}.|My daughter's first day of school is in {v}.|My daughter begins school in {v}.",
        "February|April|June|August|October|December",
        "My son starts school in {v}.|My daughter has a school holiday in {v}.",
        "My daughter's school start has been put off, so it is not {v} any more.|We have decided to teach my daughter at home instead of starting school in {v}."),
    fam("gym", "I go to the gym every {v} evening.|Every {v} evening I work out at the gym.|My weekly gym session is on {v} evening.",
        "Monday|Tuesday|Wednesday|Thursday|Friday|Sunday",
        "I go to choir on {v} evenings.|I skip the gym on {v} evenings.",
        "I cancelled my gym membership, so no more {v} evenings there.|My gym evening is not {v} any more."),
    fam("project", "I am building a {v} at home.|At home I am building a {v}.|The thing I am building at home is a {v}.",
        "bookshelf|greenhouse|chicken coop|workbench|bird feeder|bunk bed",
        "I bought a {v} from a shop.|My uncle is building a {v}.",
        "I finished building the {v}.|I abandoned the {v} I was building."),
    fam("fear", "I am afraid of {v}.|{v} frighten me.|I have a fear of {v}.",
        "spiders|heights|crowds|needles|dogs|lifts",
        "I am not afraid of {v}.|My child is afraid of {v}.",
        "I have got over my fear of {v}.|Therapy helped and {v} no longer scare me."),
    fam("volunteer", "I volunteer at the {v}.|I help out as a volunteer at the {v}.|I do voluntary work at the {v}.",
        "food bank|animal shelter|library|hospice|museum|community garden",
        "I have a paid job at the {v}.|I donated money to the {v}.",
        "I stopped volunteering at the {v}.|I used to help at the {v}, but I have left."),
    fam("phone", "I use an {v} phone.|My phone runs {v}.|The phone I carry is an {v} one.",
        "Android|iOS",
        "I do not like {v} phones.|My work laptop runs {v}.",
        "I replaced my {v} phone with one on a different system.|My phone no longer runs {v}."),
    fam("sport", "I play {v} at weekends.|At the weekend I play {v}.|My weekend sport is {v}.",
        "tennis|cricket|badminton|volleyball|golf|squash",
        "I watch {v} at weekends.|My son plays {v} at weekends.",
        "I gave up {v} after injuring my shoulder.|I no longer play {v} at weekends."),
    fam("saving", "I am saving money for a {v}.|I put money aside to pay for a {v}.|My savings are going towards a {v}.",
        "wedding|house deposit|motorbike|new laptop|trip to Peru|master's degree",
        "I took a loan for a {v}.|My friend is saving for a {v}.",
        "I have spent the savings I kept for the {v}.|I decided against the {v} and stopped saving for it."),
    fam("sleep", "I usually go to bed at {v}.|My bedtime is normally {v}.|I tend to turn in at {v}.",
        "9 pm|10 pm|11 pm|midnight|1 am|2 am",
        "I usually wake up at {v}.|I wish I went to bed at {v}.",
        "I changed my routine and no longer go to bed at {v}.|Since the baby arrived my bedtime is not {v}."),
    fam("coach", "My swimming coach is {v}.|{v} coaches me in swimming.|I am coached in swimming by {v}.",
        "Ines|Kofi|Marta|Deepak|Yusuf|Hana",
        "My swimming partner is {v}.|I coach {v} in swimming.",
        "{v} stopped coaching me.|I changed swimming coach and am no longer with {v}."),
    fam("novel", "I am writing a novel about {v}.|The novel I am writing is about {v}.|I am working on writing a novel about {v}.",
        "pirates|a lighthouse keeper|time travel|a chess prodigy|a haunted hotel|the first moon colony",
        "I am reading a novel about {v}.|My aunt wrote a novel about {v}.",
        "I shelved my novel about {v}.|I finished and published my novel about {v}."),
    fam("meeting", "My team has a meeting every {v} morning.|Our team meets every {v} morning.|Each {v} morning my team holds a meeting.",
        "Monday|Tuesday|Wednesday|Thursday|Friday|Saturday",
        "I have no meetings on {v} morning.|I have a dentist appointment on {v} morning.",
        "The team meeting has moved away from {v} morning.|We cancelled the {v} morning meeting for good."),
    fam("food", "My favourite food is {v}.|I love {v} more than any other food.|The dish I like best is {v}.",
        "ramen|biryani|lasagne|tacos|pho|falafel",
        "I cooked {v} last night.|My partner's favourite food is {v}.",
        "I went off {v}; it is not my favourite any more.|I used to like {v} best, but I have changed my mind."),
    fam("tax", "I need to file my taxes by {v}.|My tax return is due by {v}.|The deadline for my taxes is {v}.",
        "15 April|30 June|31 July|15 October|31 December|31 January",
        "I need to renew my passport by {v}.|My company needs to file its taxes by {v}.",
        "I have already filed my taxes, well before {v}.|I was given an extension, so {v} is no longer my deadline."),
    fam("surgery", "I am due to have surgery on my {v}.|I am going to have an operation on my {v}.|I have surgery on my {v} coming up.",
        "knee|shoulder|wrist|hip|ankle|back",
        "I had surgery on my {v} years ago.|My father is due to have surgery on his {v}.",
        "My {v} surgery has been cancelled.|I have now had the surgery on my {v}."),
    fam("flat", "I share my flat with {v}.|{v} is my flatmate.|I live in a flat together with {v}.",
        "Noor|Stefan|Lucia|Kwame|Mei|Arjun",
        "I used to share a flat with {v} at university.|I work with {v}.",
        "{v} has moved out.|I live alone now that {v} has left."),
    fam("goal_read", "I want to read {v} books this year.|My aim for the year is to read {v} books.|This year I plan to get through {v} books.",
        "ten|twenty|thirty|forty|fifty|sixty",
        "I read {v} books last year.|I want to write {v} poems this year.",
        "I have lowered my reading goal; it is not {v} books any more.|I already reached my goal of {v} books."),
    fam("plant", "I grow {v} on my balcony.|There are {v} growing on my balcony.|My balcony is where I grow {v}.",
        "tomatoes|chillies|strawberries|herbs|sunflowers|lettuces",
        "I buy {v} from the market.|My neighbour grows {v} on their balcony.",
        "The {v} on my balcony all died.|I stopped growing {v}."),
    fam("bank", "I bank with {v}.|My bank account is with {v}.|{v} is the bank I use.",
        "Harbor Trust|Northfield Bank|Cedar Credit Union|Bluepeak Bank|Orchard Savings|Summit Mutual",
        "I applied for a job at {v}.|My partner banks with {v}.",
        "I closed my account with {v}.|I switched banks and left {v}."),
    fam("course", "I am enrolled in a {v} course.|I signed up for a course in {v} and I am taking it.|I am currently studying {v} on a course.",
        "pottery|bookkeeping|first aid|photography|welding|public speaking",
        "I teach a {v} course.|I am thinking about a {v} course.",
        "I completed the {v} course.|I dropped out of the {v} course."),
]


def value(values: list[str], i: int) -> str:
    return values[i % len(values)]


def pairs(families: list[dict], split: str) -> list[dict]:
    out = []
    for f in families:
        say, values, other, update = f["say"], f["values"], f["other"], f["update"]
        built = []
        for i, (a, b) in enumerate([(0, 1), (0, 2), (1, 2), (1, 0), (2, 0), (2, 1)]):
            built.append(("duplicate", say[a].format(v=value(values, i)), say[b].format(v=value(values, i))))
        for i in range(3):  # another value
            built.append(("near", say[i].format(v=value(values, i)), say[(i + 1) % 3].format(v=value(values, i + 1))))
        for i, (s, o) in enumerate([(0, 0), (1, 1), (2, 0)]):  # another meaning, same value
            built.append(("near", say[s].format(v=value(values, i)), other[o].format(v=value(values, i))))
        for i in range(3):  # a general statement against a specific one: only one implies the other
            a, b = GENERAL[f["name"]], say[i].format(v=value(values, i))
            built.append(("near", a, b) if i % 2 == 0 else ("near", b, a))
        for i, (s, u) in enumerate([(0, 0), (1, 1), (2, 0), (0, 1)]):
            built.append(("update", say[s].format(v=value(values, i)), update[u].format(v=value(values, i))))
        kinds = ["same"] * 6 + ["value"] * 3 + ["meaning"] * 3 + ["general"] * 3 + ["changed"] * 4
        for n, ((label, a, b), kind) in enumerate(zip(built, kinds, strict=True)):
            out.append({"id": f"{split}-{f['name']}-{n:02d}", "split": split, "family": f["name"], "label": label, "kind": kind,
                        "a": a[0].upper() + a[1:], "b": b[0].upper() + b[1:]})
    return out


def main() -> None:
    rows = pairs(VAL, "val") + pairs(TEST, "test")
    (HERE / "pairs.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(len(rows), "pairs written")


if __name__ == "__main__":
    main()
