# A fence that returns one string changes nothing
Symptom: A read-fence hook returned the wrapped text as a single string and the model still saw the original output.
Cause: A bare-string replacement of the tool output is ignored; image, PDF and default-mode search results cannot be fenced at all.
Fix: Keep the tool-response shape in the replacement, match shell output too, deny reading PDF, image and notebook files in room profiles, and use the search tool in content mode only.
Tags: fence, hooks, injection
Source: docs/adr/0004-spike-injection-fence-child.md
Cost note: One short note; saves a fence that looks installed but protects nothing.
