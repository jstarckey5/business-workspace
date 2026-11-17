# Change impact

If a fact changes, re-check what depends on it (DESIGN 3.3). One line per fact kind. Opaque piece ids and room ids only: a name here is refused. Impact flags that arise from sealed events live in the sealed repo and surface only to the person in `eng status`.

Line form: `- fact: <kind> (<piece id>/<scope>) -> re-check: <piece id> <what>[, ...]; owner: <person id|both>`. Kinds: price, claim, recommendation, consent, retention-date, contact-status.

- fact: price (pc_clients/*) -> re-check: pc_outreach drafts that cite it, pc_business interactions that mention it; owner: both
- fact: claim (pc_outreach/*) -> re-check: pc_outreach drafts that carry its claim id, pc_outreach prospect research that reuses it; owner: both
- fact: recommendation (pc_clients/*) -> re-check: pc_clients client messages that carry it; owner: both
- fact: consent (pc_business/*) -> re-check: pc_outreach drafts and campaigns for that contact, pc_business next actions; owner: both
- fact: retention-date (pc_business/*) -> re-check: pc_outreach drafts and research for that contact, pc_business derived views; owner: both
- fact: contact-status (pc_business/*) -> re-check: pc_outreach campaigns that include that contact, pc_clients door-two notes; owner: both
