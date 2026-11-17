# A quoted tilde does not expand
Symptom: A script or hook could not find a file named with a quoted ~, or failed on a newer shell feature.
Cause: A quoted tilde does not expand, and the macOS system bash is version 3.2 with no associative arrays.
Fix: Write "$HOME/..." and quote every path; write shell for bash 3.2.
Tags: shell, paths
Source: design/DESIGN.md
Cost note: One short note; saves a hook that silently never runs.
