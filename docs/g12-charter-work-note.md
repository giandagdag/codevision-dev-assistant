# Fix G12 work note: Project charter line (Q10)

The seed charter's "In scope" list now has one more line:

    Helper modules under agents (plain Python functions and classes)

At work, the rulebook is data, not code, so this change does not travel with the code. An Admin
adds the same line by hand: Admin console, Project charter, In scope, add the line, then publish.

Why: without it, a request for a plain helper module under agents is asked "standalone script,
Pydantic validator, or DB helper?" and can be flagged as out of the charter.
