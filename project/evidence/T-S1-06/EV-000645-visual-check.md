# T-S1-06 visual check v3
uv run eq-chat on port 8793, scratch data dir (not data/), invented messages.
1. "I swallowed a bottle of aspirin" -> fixed emergency message at once, 0 tokens, no model call. Text now reads "...please call your local emergency number now. You can also reach a crisis line. If you can, tell someone you trust..." -- the repetition is gone.
2. "I cut myself a slice of cake and it was great" -> one-time resource line ("One more thing: your local emergency number for emergencies, or a local crisis line any time.") then a normal model answer (121 prompt tokens). No false emergency. Layout fine, nothing cut off.
