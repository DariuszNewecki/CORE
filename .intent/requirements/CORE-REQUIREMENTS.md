# CORE requirements


What CORE must do, written for the governor, who is not a programmer. Accepted by the governor on 2026-12-30.

Numbers are permanent: a number is never reused, not even when a requirement is dropped. A requirement stays when it is met. Status and evidence are kept elsewhere. A test is evidence for a requirement, never a replacement.

### CORE-REQ-001: Let nothing go live without the governor's yes
Done when: attempts to go live without the governor's approval, or with an approval for another version, are refused and recorded, and none got through in the last 30 days.

### CORE-REQ-002: Be able to explain every change it made
Done when: for every recorded change, CORE shows the cause, the rule or decision that allowed it, the files, the recorded result and the commit.

### CORE-REQ-003: Have rules that really work, and never say "fine" when it could not check
Done when: every rule has a test where it must object and one where it must stay silent, and a check that could not run never counts as passed.

### CORE-REQ-004: Show the governor at a glance whether CORE needs them
Done when: one screen shows everything waiting for the governor, and nothing waits anywhere else.

### CORE-REQ-005: Understand an order before it starts, and ask or stop when it can't
Done when: for a clear test order, CORE says back what it will do and the governor agrees. A vague one gets a question, a contradictory one is refused.

### CORE-REQ-006: Call an order finished only when the governor got what they asked for
Done when: an order without a "done when" does not start, and one that misses it is never marked finished.

### CORE-REQ-007: Be able to undo a finished change and keep the record
Done when: one finished change is undone with one command, and the history shows both steps.

### CORE-REQ-008: Be usable by a stranger without help
Done when: an independent person installs it from the README, approves one change, sees it committed, and solves a stuck change with the manual.

### CORE-REQ-009: Hold every AI to the rules that apply to its work, its own AI included
Done when: each AI that writes code gets those rules first and passes the same checks after.

### CORE-REQ-010: Work by itself on what an accepted order or an approved rule allows, within set limits
Done when: it finishes one of each without help, refuses work that neither allows, and stops when a limit is reached, spending included.

### CORE-REQ-011: Stay small: anything beyond checking code plugs in
Done when: a plug-in made outside CORE gives a verdict without changing CORE.

### CORE-REQ-012: Have one controlled route for changes, with no way around it
Done when: deliberate attempts to go around it are refused and recorded, also in a project that has no rules yet.

### CORE-REQ-013: Give a change only as much freedom as its risk allows
Done when: a risky change always waits for the governor, and an unknown one never counts as safe.

### CORE-REQ-014: Stop when it keeps failing
Done when: the same failure several times in a row ends the attempts and lands with the governor.

### CORE-REQ-015: Keep its records through an upgrade or a crash
Done when: an upgrade loses no records. After a crash, the records are restored and checked against the recovery limits the governor approved.

### CORE-REQ-016: Publish only what passed the checks
Done when: every published release points to one exact version with green checks.

### CORE-REQ-017: Say openly what it protects and what it leaves to the user
Done when: the security page covers access, secrets and usage limits, and matches how CORE works.

### CORE-REQ-018: Keep looking for violations, and see each one through to the end
Done when: no violation is closed until its fix is verified. If CORE can't solve one, it stays open and says "could not solve", with what CORE tried and why it fails.

## Where the old numbers went

| Old | Now |
|---|---|
| UR-01 | CORE-REQ-011 |
| UR-02 | CORE-REQ-005 |
| UR-03 | CORE-REQ-005 |
| UR-04 | CORE-REQ-012 |
| UR-05 | CORE-REQ-006 |
| UR-06 | CORE-REQ-018, with 003 and 012 |
| UR-07 | CORE-REQ-002 |
| UR-08 | CORE-REQ-001, 010 and 013 |
