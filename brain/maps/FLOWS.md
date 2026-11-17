# Flows

One line per profile (DESIGN 2.4). The profile names and the `web=` value must equal `brain/policy/<profile>.yaml`; `eng audit` checks drift. B' is non-public personal data; K is credentials; "a way out" is web, send or a write outside the folder.

- free: started=workspace-root web=yes; reads the main repo and open pieces' non-B' files; B', the sealed repo and K are unreadable
- research: started=empty-directory web=allowlist; reads nothing in the tree; input is a typed brief of legal name, domain and public URL
- crm: started=pieces/business web=none; reads the CRM (B'); typed-field imports only
- drafting: started=pieces/outreach web=none; reads outreach and the CRM's contact and consent records (B'); drafts only, a person sends
- room: started=pieces/clients/<room> web=none; reads that one room plus the open brain; no git, no connectors; output fenced
- admin: started=dedicated-clone web=none; a clone with no rooms and no pieces; control-plane changes only, the other operator approves
