# Piece map

One line per registered piece, in the order of `registry/pieces.yaml`. The fields must equal the registry (`eng audit` checks drift, including against what is cloned). Rooms inside `pc_clients` are named by opaque id and are never listed here.

- pc_clients: kind=sealed-repo repo=bw-clients path=pieces/clients seal=yes; holds: one sealed room per client; the client registry (names, aliases, canaries) lives only there
- pc_business: kind=open repo=bw-business path=pieces/business seal=no; holds: the in-house CRM; all of it is B' (personal data), so its sessions have no web
- pc_outreach: kind=open repo=bw-outreach path=pieces/outreach seal=no; holds: prospect research, drafts, marketing; drafts and research are B'; a person sends
