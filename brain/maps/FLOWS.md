# Flows

One line per profile (DESIGN 2.4). Every profile is held by deny rules and hooks (`enforce: rules`), not the OS sandbox (CR-20). The profile names and the `web=` value must equal `brain/policy/<profile>.yaml`; `eng audit` checks drift. B' is non-public personal data; K is credentials; "a way out" is web, send or a write outside the folder.

- free: started=workspace-root web=yes; reads the main repo and open pieces' non-B' files; B', the sealed repo and K are denied by rule (accident catchers)
- research: started=empty-directory web=allowlist; reads nothing in the tree; input is a typed brief of legal name, domain and public URL
- crm: started=pieces/business web=yes; reads the CRM (B'); typed-field imports; raw mail only as data-labelled files
- drafting: started=pieces/outreach web=yes; reads outreach and the CRM's contact and consent records (B'); drafts only, a person sends
- room: started=pieces/clients/<room> web=yes; reads its own room, the open brain and the open pieces (CRM and outreach included); other rooms, the registry and rates files are denied by rule; no connectors; output fenced
- admin: started=dedicated-clone web=none (the default; the owner may change it); a clone with no rooms and no pieces; control-plane changes only, the other operator approves
