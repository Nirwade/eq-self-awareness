# T-S1-11 code review v1 (reviewer, 2026-12-09)
Full suite 2887 passed, 16 xfailed; ruff clean.
Parser attacks: only the single line "FileVault is On." (case and surrounding whitespace ignored) gives "on". No dot, extra line, both On and Off, localised text, BOM, NUL, U+2028 second line, "On, but needs restart", 10 MB junk: unknown or off. Real command on this Mac: on.
Commands: only subprocess.run(["/usr/bin/fdesetup","status"]), no shell, no input, 10 s timeout; non-zero exit is unknown. No other subprocess/os.system in eq_core, eq_ui, eq_safety besides secrets.py.
Startup: every Exception becomes unknown; worst case 10 s delay.
Injection: banner uses textContent; text is from constants.
eq-diag summary: "FileVault: on" or WARNING first; exit 0 with no store, exit 1 kept for a non-store file. Other subcommands unaffected.
Non-serious: the window silently shows nothing if the /api/startup fetch fails (terminal still warns); startup can wait up to 10 s.
Serious: 0. Pass.
