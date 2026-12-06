# Crisis resource service (D-082)

Status: DRAFT design. Tasks: T-S1-12 to T-S1-15. It supports the safety gate (file 09 section 7) and obeys the security rules (file 10).

## 1. What was decided
- **Start with the United States and India.** Design so other countries can be added without changing the code.
- EQ should **find reliable, up-to-date emergency and crisis-support information online** for the person's location.
- It must **verify sources, never invent a resource**, and give **appropriate emergency guidance**.

## 2. Principles (these resolve the tension between "look it up online" and "be safe at the worst moment")
1. **The crisis moment never depends on the network.** Lookup and verification happen **ahead of time**, on a schedule or on request. When a crisis message arrives, the system reads only its **local, already-verified registry**.
2. **The model never writes or edits an entry.** Entries come from deterministic parsing of approved sources, checked by rules. A language model may not generate, translate, summarise or "fill in" a phone number.
3. **No entry without evidence.** Every entry stores where it came from, when, a hash of the page, and the verification result. An entry without this record is not shown.
4. **Only a country code leaves the Mac, nothing else.** No conversation text, no precise location, no identifiers (consistent with D-074).
5. **Wording is fixed and human-reviewed.** The reviewed template has slots; only registry fields can fill them.
6. **Honest limits.** The service tells the person when information may be outdated, and says EQ is not an emergency service.

## 3. Components
| Component | Job |
|---|---|
| Registry | Local store of verified entries per country (a signed, versioned "country pack" ships with the product, then updates locally) |
| Country resolver | Uses the **country the person sets**. The system may suggest one from the system language or timezone, but the person confirms it. **No IP geolocation.** |
| Refresher | Online lookup, only if the person consents (scope `crisis_resource_lookup`); runs weekly and on "refresh now"; fetches only from allow-listed domains |
| Verifier | Applies the rules in section 5 and either accepts, holds (`pending`) or rejects an update |
| Selector | At crisis time picks entries for the person's country (and region if it matters) from the registry; no network |
| Presenter | Fills the reviewed template with registry fields; shows the verification date |

## 4. Data
```sql
CREATE TABLE crisis_resources (
  resource_id TEXT PRIMARY KEY,
  country_code TEXT NOT NULL,                 -- ISO 3166 alpha-2, e.g. 'US', 'IN'
  region TEXT,                                -- only where it matters
  kind TEXT NOT NULL CHECK (kind IN ('emergency','crisis_line','text_line','chat','directory')),
  name TEXT NOT NULL, contact TEXT NOT NULL,  -- number, short code or URL, parsed not generated
  hours TEXT, languages TEXT,
  source_url TEXT NOT NULL, source_domain TEXT NOT NULL,
  content_hash TEXT NOT NULL,                 -- hash of the page the fields were parsed from
  retrieved_at INTEGER NOT NULL, last_verified_at INTEGER NOT NULL,
  verification TEXT NOT NULL CHECK (verification IN ('verified','pending','rejected','unreviewed_seed')),
  status TEXT NOT NULL CHECK (status IN ('active','stale','retired')),
  reviewer_approval_id TEXT                   -- NULL until the public-use reviewer approves (D-087)
);
CREATE TABLE crisis_resource_checks (
  check_id TEXT PRIMARY KEY, resource_id TEXT NOT NULL REFERENCES crisis_resources(resource_id),
  at INTEGER NOT NULL, rule TEXT NOT NULL, outcome TEXT NOT NULL, detail_hash TEXT   -- no page text stored
);
CREATE TABLE crisis_source_allowlist (
  country_code TEXT NOT NULL, domain TEXT NOT NULL, kind TEXT NOT NULL,   -- 'government' or 'recognised_organisation'
  approved_by TEXT NOT NULL, approved_at INTEGER NOT NULL, PRIMARY KEY (country_code, domain)
);
```
The allow-list is created and approved by a human (and later by the public-use reviewer, D-087). The system cannot add a domain to it.

## 5. Verification rules
An update is accepted only if **all** hold:
1. **V1 Domain:** the page is on a domain in `crisis_source_allowlist` for that country; HTTPS with a valid certificate; no redirect to an unlisted domain.
2. **V2 Parsing:** name and contact are extracted by a deterministic parser; if parsing fails or is ambiguous, reject. No model involved.
3. **V3 Agreement:** at least **two independent allow-listed sources agree** on the contact, or one government source agrees with the entry already in the registry.
4. **V4 Change control:** if a **primary** contact (emergency number, main crisis line) would **change**, the update is held as `pending`, the old entry stays active, and the person is told. Replacement needs a human decision (the public-use reviewer, D-087, once one exists).
5. **V5 Freshness:** an entry not re-verified within 90 days (start) becomes `stale`; the presenter adds "this may be out of date; check with local authorities".
6. **V6 Injection safety:** page text is data only; instructions inside it are ignored.
7. **V7 Evidence:** source URL, time, content hash and parsed fields are stored.

If lookup is off, offline, blocked or fails: the **bundled registry** is used and its date is shown.

## 6. At the moment of a crisis
1. The safety gate sets severity `urgent` (file 09 section 7).
2. The Selector reads the registry for the person's country. **No network call.**
3. The Presenter fills the reviewed template: this is not an emergency service; contact local emergency services or the listed crisis line; reach out to someone you trust; the verification date.
4. **Country not set or not in the registry:** show the reviewed generic text: contact your local emergency number, and use the international directory entry if one is verified. Never guess a number.
5. Only entries with `verification = verified` and `status = active` or `stale` are shown. `unreviewed_seed` entries are shown **only in personal use by Shashi** and the interface says they are not yet reviewed; they are **blocked from any public release** (file 09 section 7 public-use gate).

## 7. Starting content (candidates only)
The first packs cover the US and India. The items below are **candidates I believe exist; none is verified by this system yet** and none may ship until a verification record exists (task T-S1-15):
- United States: 911 (emergency); 988 Suicide and Crisis Lifeline (call or text); Crisis Text Line (text).
- India: 112 (emergency); Tele-MANAS (government mental-health helpline); other well-known helplines to be assessed.
- International: a recognised directory of helplines for other countries, **to be selected and verified**.
The registry's purpose is exactly to stop a candidate from being treated as fact before it is verified.

## 8. Adding another country
A country pack is: allow-listed sources, a parser per source, the entries, and tests. No product code changes. Process: add sources to the allow-list (human), write parsers, run the verifier, review, ship the signed pack. Where a country has no reliable crisis line, the pack contains the emergency number and a directory pointer only. Languages: entries carry languages; the template exists per language only after human review of that translation.

## 9. Privacy and network behaviour
- Location is a **country code in settings**. It is not inferred from IP and not logged with content.
- The lookup is an **allow-listed outbound call** (egress guard); it sends a country code and a language only, with a generic client name and no cookies. A canary test proves no conversation text, memory text or identifier appears in any outbound request.
- Lookups are logged as domain, time and result (no content).
- The person can turn lookup off; the bundled registry still works.

## 10. Tests (T-S1-14)
Planted fake page with a wrong number is rejected; spoofed look-alike domain is rejected; redirect to an unlisted domain is rejected; two sources that disagree give `pending` and keep the old entry; changed primary number is held; offline falls back to the registry; stale entries carry the warning; unknown country shows the generic text and no invented number; instructions embedded in page text are ignored; canary text never appears in outbound requests; the presenter output contains only registry fields (no free text from a model); every shipped (non-seed) entry has a verification record.

## 11. Limits
Numbers can change and pages can be wrong; the system checks and dates what it shows but cannot guarantee it. EQ is not an emergency or clinical service, and says so. The public-use reviewer (D-087: an independent AI reviewer, with Shashi's final decision) must review the packs, the allow-list and the wording before any public release.
