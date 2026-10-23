# Inbox: part 5, discovery answers and new text (verbatim)

Pasted by Shashi on 2026-10-23 in answer to discovery group 2, saved word for word. Not edited. Three long documents in the same message are not repeated here because they are identical to files already in the repository (spot-checked by searching for distinctive lines): the Master Research Specification (`claude/research/MASTER_RESEARCH_SPEC_draft.md`), the direction text (`claude/research/DIRECTION_DRAFT_from_llm.md`) and the memory consolidation note (`claude/research/MEMORY_CONSOLIDATION_note.md`).

---

ok lets do it then 
“New and unique” is a belief I can’t confirm. I know of related published work on memory for LLM agents, generative agents, user modelling and emotion-aware AI. Your project may still be new in its specific combination: evidence-linked beliefs, forgetting rules, safety limits and honest evaluation. A paper needs a precise claim, not “nobody did this”, so this needs a literature check.

Comparing with other products is hard to make fair. DeepSeek is a model, while your system is a memory and person-model layer. Comparing them only means something if every system gets the same tasks and the same scoring. I don’t recognise “hermes-agent” or “open worker” with certainty, so I won’t guess what they are.  dude i just gave an example it is not litterly means we need to comprare our porject with them that is non sense , we need to compare it with the baseline similar to ours 

Public code and private data pull against each other. The code can be open, but your personal data must never enter the repository. We’ll need a clear rule for that., yes it can be like users cannot use that part at all make them private 

I a building a self aware eq (emotional quotient) EQ (Emotional Quotient) ai model  measures emotional and social competencies that often drive leadership, teamwork, and real-world success and which is the ability to perceive, understand, manage, and use one's own emotions as well as the emotions of others a lot of AI systems solving problem of math and production which they are every good it but humans need more then that ai model intelliegent enough to understand user emotions and ideas and challenges, features and success and use the logical math , that laready current ai models are doing combined , what there results are going to look like self aware eq ai model shoould be able to understand human emotons well eg if u wanted the problem statement well enoughly deeply then working and delivering that product becomes easy, accurate, and efficient) right now i want to solve that problem by buidling new alogrtithm , new logical functions and lot more new feautures in ai and explore and adapt them, i want to prove that self aware eq ai model gives far more better results then current ehitng llm ddeep seek or any other , for that i will add baaliation study like a plane lllm results output to by using the same llm + our self aware eq ai model  and see the results , Measurement: What test or metric will prove the improvement? this is sometihng u 10+ ai engineer and me and client needs to discuss

Literature check. Have you searched for related work yet? What did you find, and what is different about your idea? this is something we planned to start right instead of creating dataset pipleline, i already added this and u r asking again as if u do not know anything at all , did u not read the content i shared and the project folders that were added, i want u to read each and every single file from self aware eq and understand and memoerise imp things 

The comparison. Which systems should it be compared with, and which tasks? Please tell me what you mean by “hermes-agent” and “open worker”.  these just examples i have given to u, does not mean they are used as baseline, we need to think about whch baselines we can pick 

Remembering: Can the AI remember a fact from an earlier conversation?  this one we need to test

1. Correcting: If you tell it that something it remembered is wrong, does it update the information?

this needs to be tested 
 Forgetting: If you ask it to forget something, does it stop using that information? this needs to be tested 
Personalized advice: Can it use your previous conversations to give more relevant answers? yes ths needs to be tested
we will create different agents for validation and testing so the work can be done easily for every single updated  without manual inputs 
these points are only few examples there are many more like this

How much time can you spend on the project each week, ? i would go by everyday hours so atleast i am gonna speand 2-3 hours each on this project and in the same process i want to learn what an ai engnner does upgrade my skills 
Do you have a deadline? rougly in a month i need tostart working on demo it is important 

Money and computing. What is your monthly budget for paid APIs, and do you have access to a GPU yet (you were looking for a free one)? i am looking for free one as of now , as we scale if we get fruitfull results then we can apply for sponshipship 

1. Priority if time runs short. If you can’t finish everything, which comes first: the paper, the open-source platform, or the polished demo?  its a paper 
Why it matters: three audiences need different things, and I want to know which one wins a trade-off.

AI assistant that learns about you over time, understands your behavior and goals, remembers important experiences, and uses that knowledge to give more personalized advice.

What I have completed

* Project setup: Python environment, Git, tests, and code quality checks are configured.
* Document ingestion: The system can accept documents, preserve the original safely, and track them by unique hashes.
* Text and PDF extraction: Both are implemented and tested, including a real PDF.
* Research started:  decided to study human behavior and psychology before designing the final dataset and model.
* Memory design:   documented how the AI should remember facts, update beliefs, track outcomes, forget information, and distinguish facts from assumptions.
* What remains to be done
   * Continue researching human behavior and memory.
   * Define the mathematical framework and dataset.
   * Build the remaining document-processing stages, such as normalization and quality checks.
   * Implement and evaluate the actual personalized AI assistant.
   * Test whether its memory and advice improve over time.

* Project setup: Python 3.12, `uv`, Git, `pytest`, and `ruff` are configured.
* Git and privacy protections: Private data and secret files are excluded from Git.
* Document ingestion: The system can accept a file, calculate its SHA-256 hash, preserve the original, and record it in a registry.
* Text extraction: It can extract text from TXT files.
* PDF extraction: It uses `pypdf` and supports different extraction methods without overwriting previous outputs.
* Testing: The log records 35 passing tests for the extraction implementation, along with successful checks on a real text-based PDF.
* Research: The research roadmap has started, including work on how people form impressions and update their beliefs.

The log describes the future assistant as having several kinds of memory:

* Episodic: What happened in a particular experience.
* Semantic: Facts and preferences about you.
* Behavioral: Patterns that repeat over time.
* Goal: Your short-term and long-term goals.
* Social: Your relationships and relevant context.
* Outcome: What worked, what failed, and why.
* Identity and time: How your values, habits, beliefs, and priorities change.

The assistant should also connect its beliefs to evidence, track uncertainty, and update old beliefs when new evidence contradicts them
The latest decisions add rules for how the assistant should treat personal memories:

* Separate facts from emotional interpretations.
* Don't treat a guess about your feelings as a confirmed fact.
* Don't increase confidence just because a memory was recalled repeatedly.
* Let you mark memories as painful, embarrassing, fun, neutral, or something you've moved past.
* Avoid bringing up sensitive memories unnecessarily.
* Respect explicit deletion requests.
* Prefer helping you reframe and accept unpleasant thoughts rather than simply suppressing them.
* Keep personal data out of model training by default.
* he major future work includes:
   1. Finish researching human behavior and psychology.
   2. Decide what the assistant should learn and how to measure it.
   3. Design the dataset and memory schemas.
   4. Implement normalization and the remaining document-processing stages.
   5. Build and test memory updating, forgetting, consolidation, outcome learning, and personalized recommendations.
   6. Add stronger privacy and safety protections before making the system public.
The log also leaves research questions open, including how to measure memory confidence, how to learn from outcomes, and how to update model weights without damaging existing capabilities.

   7. 
      1. Memory: Store experiences, facts, goals, relationships, behavior patterns, and outcomes over time.
      2. Emotional intelligence: Infer emotions from evidence without pretending the AI feels emotions.
      3. Learning: Learn from results and feedback while keeping unknown feedback separate from success or failure.
      4. Identity: Track how a person's beliefs, priorities, and behavior change without erasing history.
      5. Privacy: Protect sensitive information and avoid saving unsupported assumptions about people.
      6. Unpleasant memories: Prefer acceptance and reframing over simply suppressing thoughts.
      7. Research: The roadmap has started, but many designs and implementation details remain unfinished
   8. 

1st read all the content and understand and next i am goona share some more content here ok once i say done then read everything i shared in chat and reorder them in order and do not assume anything ask questions if u have doubts 
