# Observations: feedback, the personal world, and memory over time

Written by Shashi, 2026-10-04 (reframed for clarity with Claude; no points removed).

## 1. Feedback and outcomes

When the user gives no response, that means "no feedback observed." It is unknown. It is not a success and it is not a failure, so it must never be counted as a high or a low rating. In the same way, words are signals, not scores. "Thanks" does not automatically mean 9, and "I'm happy" does not automatically mean 10. These signals are useful, but whether the actual outcome was successful has to be decided by a separate step.

The full chain looks like this:

```
AI recommendation
        ↓
User action
        ↓
Actual outcome
        ↓
User feedback
        ↓
Outcome evaluation
        ↓
Learning signal
```

The outcome evaluation can draw on several kinds of signal: an explicit rating from the user, an explicit statement of success or failure, the user's satisfaction, whether the task was completed, the objective outcome, the user's later behavior, a correction from the user, and the case where there is no evidence at all. "Unknown" is always kept as its own value, separate from "good" and "bad."

## 2. The user's personal world as a relationship graph

The system should model the part of the world that matters to this particular user as a structured network, for example:

```
User
│
├── Family
│   ├── Parent
│   ├── Sibling
│   └── Relative
│
├── Partner
│
├── Friends
│   ├── School friends
│   ├── College friends
│   ├── Work friends
│   └── Online friends
│
├── Professional world
│   ├── Manager
│   ├── Professor
│   ├── Colleagues
│   └── Peers
│
├── Education
│   ├── University
│   ├── Courses
│   └── Research
│
└── Broader world
    ├── News
    ├── Politics
    ├── Economy
    └── General knowledge
```

These groups are not separate boxes. One person can sit in more than one place, and roles change over time. A professor can also be a research collaborator. A colleague can become a friend. A friend can work at a company that matters for the user's career. So the system needs a dynamic relationship graph, not a fixed tree. (From my earlier notes: the graph also includes people the user looks up to and people the user dislikes, because both affect decisions.)

Not every piece of information should be pulled into every situation. Nothing is deleted. Instead, for each situation the system retrieves only the relevant part of the graph (the relevant subgraph). The rest stays stored, ready for when a different situation needs it. This is a major design principle to keep.

## 3. Memory, identity and time

Memory always carries time. The memory design now has eight types:

| Memory | Purpose |
|---|---|
| Episodic | What happened |
| Semantic | Known facts and preferences |
| Behavioral | Recurring patterns |
| Goal | Current and long-term goals |
| Social | Important people and relationships |
| Outcome | What worked and what failed |
| Identity | Stable characteristics and continuity |
| Temporal | How all of these changed over time |

A current state is not a permanent identity. "The user is stressed right now" must not turn into "the user is a stressed person" unless evidence gathered over a long period shows a lasting pattern. Keeping this distinction is extremely important.

## 4. Identity that changes over time

Identity should not be made completely permanent. Instead, the person model separates a stable identity from the person's current self and state:

```text
                 PERSON MODEL
                      │
        ┌─────────────┴─────────────┐
        │                           │
  STABLE IDENTITY              CURRENT SELF
  changes slowly               changes often
        │                           │
  core values                  current goals
  long-term traits             current interests
  important life facts         current priorities
  persistent preferences       recent behavior
        │                           │
        └──────────────┬────────────┘
                       ↓
                CURRENT DECISION
```

### Three layers

The person model has three layers, each changing at a different speed.

**Stable identity** holds things that change slowly: identity and name, long-term values, persistent personality characteristics, important life history and enduring preferences. Changing anything here needs stronger evidence.

**Evolving identity** holds things that change over months or years: career direction, interests, priorities, habits, relationships, beliefs and goals. These are updated continuously.

**Current state** holds things that can change today: current emotion, current goal, current stress, current workload, current constraints and current priorities. These have the strongest influence on today's decision.

### Time, and never overwriting history

Time is the key. Suppose that three years ago the user wanted to become a software engineer, and today the user wants to become an AI researcher. The AI should not delete the old identity. It keeps both, each with a date, a confidence and a status:

```text
2026
Goal: Software engineering
Confidence: high
Status: historical

2029
Goal: AI research
Confidence: high
Status: current
```

When making a decision today, the system gives much more weight to the current state.

History is never overwritten. Instead of storing only `Goal = AI researcher`, the system keeps the whole path:

```text
Goal history

2026:
Software engineering
↓
2027:
AI/ML engineering
↓
2028:
AI research
↓
Current:
AI research
```

Then the system can reason: "The user previously pursued software engineering, but recent interactions consistently indicate a shift toward AI research." That is much better than pretending the earlier goal never existed.

### Letting evidence challenge the model

Repeated behavior must be allowed to challenge what the system believes about the person. Say the system believes "the user prefers working alone." Over the next eight months the user joins a research group, works often with collaborators, enjoys team projects and seeks discussion with peers. The system should not answer, "My memory says you're an introvert, so that's permanent." It should update:

```text
Old belief:
Prefers independent work
Confidence: 0.82

New evidence:
Repeated collaborative behavior

Updated:
Prefers independent work in some contexts,
but enjoys collaboration in research contexts.
Confidence: 0.67
```

Over time the system may find that the original statement was simply too general. This is an important capability: the person model should be able to become more precise, not just swap one value for another.

### Identity as a versioned, time-aware model

So the architecture changes slightly. Instead of "stable identity never changes," identity is a versioned, time-aware model. Every belief about the person is stored as a claim with its evidence, confidence, when it was first observed, when it was last confirmed, the contexts where it applies, and its history:

```text
Claim
+
Evidence
+
Confidence
+
First observed
+
Last confirmed
+
Context
+
History
```

For example:

```text
Preference:
Likes working independently

Confidence:
0.72

Evidence:
12 observations

Contexts:
Deep research work

Exceptions:
Group brainstorming

Last confirmed:
2026-09

Previous versions:
...
```

Now the AI does not have to choose between "you never change" and "I forget who you were." It can say: "You changed, and I know how you changed." This is the longitudinal person model I want.
