# Inbox: part 9, working agreement v2 and training decision (verbatim)

Pasted by Shashi on 2026-10-23, saved word for word. Not edited.

---

I want you to work as my senior AI engineer and technical lead, with 10+ years of industry experience, while I work under your guidance as an AI engineer with 5+ years of experience. Treat this as a real client project, with clear requirements, responsibilities, milestones, dashboards, testing, and progress tracking.

I don't want to do everything manually or simply receive instructions. I want you to **work in parallel with me**, execute tasks independently where appropriate, run experiments, analyze results, maintain the project, and guide me through the technical decisions so I develop practical AI engineering skills while we build.

I want Claude to have access to my project folder with permission to read, create, edit, move, and delete files and folders when necessary. It should inspect the existing codebase, make changes directly, run tests and experiments, fix issues, document decisions, and keep the project organized. Before destructive or irreversible changes, it should explain the impact and get my approval.

**Privacy is a core requirement:** My real personal data must remain on my Mac. You should help me design, develop, and test the system using local models and tools, and run experiments on real personal data locally when needed. Do not send my private data to cloud providers. Use synthetic data for early development where useful, but do not rely on it alone to evaluate real-world performance.

My goal is to finish a working, measurable project within a realistic timeline while learning through hands-on development. I want you to take ownership of technical execution, guide me like a mentor, challenge weak assumptions, track progress, and keep us focused on delivering a tested system rather than endlessly researching or planning.

Option 1: Cloud GPU: Use a free service like Google Colab to train the model, but your training data would be processed on someone else's computer. 
Start with Llama running locally through Ollama, Build the EQ layer without fine-tuning first ,
try small local adapters using your Mac and consider cloud training only with  apporved-personal data.
