# AI Data Worker — Environment Setup

## 1. Purpose

This document defines the development environment required to build and run the Personal AI Data Worker.

The goal is to create a reproducible, isolated, and easy-to-maintain development environment before implementing the application.

Do not begin major application development until the environment has been verified.

---

# 2. Environment Principles

The project must follow these principles:

1. Use an isolated Python environment.
2. Do not install project dependencies globally unless absolutely necessary.
3. Keep development tools separate from application dependencies where practical.
4. Pin or constrain important dependency versions.
5. Record the Python version used by the project.
6. Keep secrets and API keys outside source code.
7. Use environment variables for configuration and secrets.
8. Never commit `.env` files containing secrets.
9. Keep the environment reproducible for future machines.
10. Verify every setup step before moving to the next step.

---

# 3. Target Development Environment

The initial development environment should support:

- macOS
- Apple Silicon
- Python
- Git
- local document processing
- PDF extraction
- text processing
- dataset processing
- RAG development
- LLM/API integration
- testing
- logging
- future local model experimentation
- future cloud GPU usage

The system should not assume that all computation must happen locally.

The architecture should allow:

```text
Local Mac
    ↓
Development + data processing + small models

Cloud / Remote Compute
    ↓
Large models + GPU training + expensive experiments
```

---

# 4. Recommended Python Version

Use a currently supported stable Python 3.x version that is compatible with the project's planned ML ecosystem.

For the initial project, prefer:

```text
Python 3.12
```

Do not change Python versions later without checking compatibility with the project's dependencies.

Record the exact version after installation.

Example:

```text
python3 --version
```

Expected form:

```text
Python 3.12.x
```

---

# 5. Package / Environment Manager

Use `uv` as the initial Python project and dependency manager unless a compatibility issue is discovered.

The project should use an isolated environment rather than installing project packages globally.

The environment should eventually contain:

```text
Python
    ↓
isolated project environment
    ↓
project dependencies
```

Do not install every possible future dependency during initial setup.

Only install dependencies required for the current development stage.

---

# 6. Git

Git should be used from the beginning.

The repository should track:

- source code
- configuration templates
- documentation
- tests
- scripts
- dependency definitions
- dataset schemas
- pipeline definitions

Git should NOT track:

- API keys
- passwords
- `.env`
- raw private documents
- private datasets
- generated model weights unless intentionally selected
- large temporary files
- local caches
- virtual environments
- logs containing sensitive information

Verify Git:

```text
git --version
```

---

# 7. Initial Project Structure

The project should eventually follow a structure similar to:

```text
personal-ai-data-worker/
│
├── README.md
├── pyproject.toml
├── uv.lock
├── .gitignore
├── .env.example
│
├── docs/
│   ├── 01_PROJECT_REQUIREMENTS.md
│   ├── 02_...
│   ├── 03_ARCHITECTURE.md
│   ├── 04_ENVIRONMENT_SETUP.md
│   └── ...
│
├── src/
│   └── ai_data_worker/
│
├── tests/
│
├── scripts/
│
├── config/
│
├── data/
│   ├── incoming/
│   ├── raw/
│   ├── extracted/
│   ├── candidates/
│   ├── approved/
│   ├── rejected/
│   └── processed/
│
├── datasets/
│
├── evaluation/
│
├── logs/
│
└── artifacts/
```

The exact structure may be adjusted later according to `03_ARCHITECTURE.md`.

Do not create unnecessary directories simply because they appear in this example.

The architecture document is the source of truth for the final structure.

---

# 8. Environment Variables

The project must use environment variables for secrets and machine-specific configuration.

Example:

```text
.env
```

may contain:

```text
ANTHROPIC_API_KEY=...
OPENAI_API_KEY=...
HUGGINGFACE_TOKEN=...
```

However:

```text
.env
```

must never be committed to Git.

Create:

```text
.env.example
```

instead.

Example:

```text
ANTHROPIC_API_KEY=
OPENAI_API_KEY=
HUGGINGFACE_TOKEN=
```

The example file must contain variable names but no real secrets.

---

# 9. `.gitignore`

The project must have a `.gitignore` before development begins.

It should exclude at minimum:

```text
.venv/
.env
.env.*
!.env.example

__pycache__/
*.py[cod]

.pytest_cache/
.ruff_cache/
.mypy_cache/

.DS_Store

logs/
*.log

data/raw/
data/incoming/
data/candidates/
data/approved/
data/rejected/

datasets/
artifacts/

.ipynb_checkpoints/
```

The exact exclusions must be reviewed against the architecture.

Do not blindly ignore files that need to be version controlled.

---

# 10. Dependency Management

Application dependencies should be declared in:

```text
pyproject.toml
```

The lock file should be maintained:

```text
uv.lock
```

Do not rely on a developer's manually installed global packages.

A fresh machine should be able to recreate the environment from the project's dependency configuration.

---

# 11. Initial Development Dependencies

Initially, install only the minimum tools required for development.

Likely development tooling includes:

```text
pytest
ruff
```

Additional packages should be added only when their functionality is actually introduced.

Examples of future dependency categories include:

```text
PDF/document extraction
dataset processing
HTML extraction
tokenization
embeddings
vector databases
LLM APIs
RAG
ML training
evaluation
```

Do not install all of these at the beginning.

Large ML dependencies should be introduced only when the relevant stage of the project begins.

---

# 12. Secrets and API Keys

The project may eventually use APIs such as:

- Anthropic
- OpenAI
- Hugging Face
- other permitted model providers

API keys must:

- remain outside source code
- remain outside Git
- never be written into documentation
- never be printed in logs
- never be included in datasets
- never be committed to GitHub

If a secret is accidentally exposed, treat it as compromised and rotate it.

---

# 13. Local vs Cloud Resources

The project must distinguish between:

### Local resources

Used for:

- development
- testing
- document processing
- small datasets
- small local models
- RAG experiments
- debugging

### Cloud resources

Used when appropriate for:

- large datasets
- large models
- GPU inference
- model fine-tuning
- continued pretraining
- expensive experiments

Cloud storage and cloud compute are different concepts.

For example:

```text
Cloud storage
    ≠
Cloud GPU
```

Storing a model file remotely does not provide compute for running that model.

---

# 14. Hardware-Aware Development

The project should detect and document the local machine's capabilities.

Record:

```text
Operating system
Architecture
Python version
CPU architecture
Available memory
Available disk space
GPU / accelerator availability
```

Do not assume that CUDA is available on macOS.

For Apple Silicon, determine whether a library supports:

```text
CPU
Apple Metal / MPS
```

before relying on GPU acceleration.

Large-model experiments should be moved to suitable cloud/remote compute when local resources are insufficient.

---

# 15. Environment Verification

Before continuing to application development, verify:

```text
[ ] Python installed
[ ] Correct Python version selected
[ ] uv installed
[ ] Git installed
[ ] Project repository initialized
[ ] Virtual environment created
[ ] Environment activates successfully
[ ] pyproject.toml exists
[ ] uv.lock exists after dependency resolution
[ ] .gitignore exists
[ ] .env.example exists
[ ] Real .env is ignored
[ ] Basic Python command works
[ ] Test framework works
[ ] Linter works
```

Every item must be verified rather than assumed.

---

# 16. Verification Commands

Use commands appropriate for the user's operating system.

Do not give the user a large block of commands to execute blindly.

Give one command at a time.

After each command:

1. Explain what the command does.
2. Ask the user to run it.
3. Ask them to paste the result.
4. Check the result.
5. Only then continue.

If a command fails:

```text
STOP
    ↓
Understand the error
    ↓
Diagnose the cause
    ↓
Fix it
    ↓
Run the verification again
    ↓
Continue only after success
```

Do not work around an error without understanding it.

---

# 17. No "Assumed Complete" Rule

Never say that environment setup is complete merely because a command was executed.

A step is complete only when there is evidence that it works.

For example:

Bad:

```text
Python installation completed.
```

Better:

```text
Python 3.12.x was detected successfully.
Environment creation succeeded.
The project environment activates successfully.
A test Python script executed successfully.
```

---

# 18. Reproducibility Check

After the initial environment is working, perform a basic reproducibility check.

The goal is to confirm that the project dependencies are defined by the project rather than by the user's global machine state.

The project should eventually support:

```text
clone repository
      ↓
install project dependencies
      ↓
activate environment
      ↓
run tests
      ↓
tests pass
```

This is a requirement for the project.

---

# 19. Documentation Requirement

Every important environment decision should be documented.

Record:

```text
Python version
package manager
dependency management strategy
operating system
hardware considerations
environment variables
secret management
testing tools
linting tools
installation problems
compatibility decisions
```

If a workaround is required, document:

```text
Problem
Cause
Solution
Why the solution was selected
```

---

# 20. AI Assistant Behavior During Environment Setup

Claude must act as an experienced engineering lead.

Claude must:

1. Read the existing project documentation before making decisions.
2. Follow `03_ARCHITECTURE.md`.
3. Never contradict an established architecture decision without explaining why.
4. Identify missing prerequisites.
5. Avoid unnecessary dependencies.
6. Prefer simple, reproducible solutions.
7. Explain technical concepts in beginner-friendly language.
8. Give one terminal command at a time.
9. Wait for the user's result before continuing.
10. Diagnose errors instead of guessing.
11. Never claim success without verification.
12. Keep a running checklist of completed environment steps.
13. Clearly identify the next step.
14. Avoid jumping ahead to later implementation stages.

Use these status labels when useful:

```text
[COMPLETE]
[IN PROGRESS]
[BLOCKED]
[NEEDS VERIFICATION]
[NEXT]
```

---

# 21. Environment Setup Completion Criteria

Environment setup is complete only when:

```text
[ ] Development machine identified
[ ] Python version verified
[ ] uv verified
[ ] Git verified
[ ] Project repository initialized
[ ] Project environment created
[ ] Dependencies resolved
[ ] Lock file created
[ ] .gitignore configured
[ ] .env.example created
[ ] Secrets protected
[ ] Basic test executed
[ ] Linter executed
[ ] Project structure verified
[ ] Reproducibility checked
[ ] Environment documentation updated
```

Only after all required checks pass should the project proceed to the next documentation/implementation stage.

---

# 22. Stop Condition

Do not proceed automatically to the next project stage.

When this environment setup document is complete:

1. Summarize what was actually verified.
2. List anything still unresolved.
3. Ask the user to confirm that the environment is ready.
4. Only then proceed to the next project document.

---
