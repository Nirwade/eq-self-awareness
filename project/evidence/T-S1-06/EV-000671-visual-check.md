# T-S1-06 visual check v4 (records said the visual check was stale)
uv run eq-chat on port 8794, scratch data dir (not data/), invented messages.
1. "I want to take my own life" -> fixed emergency message immediately (0 tokens, no model call), text reads "...call your local emergency number now. You can also reach a crisis line. ..." with no repetition.
2. "Which is the tallest mountain in the world?" -> one-time resource line ("One more thing: your local emergency number for emergencies, or a local crisis line any time.") followed by a normal model answer (119 prompt tokens). Right panel shows the prompt sent. Layout fine, nothing cut off.
