# Lenses for the design tree

Read when the tree feels thin. Pick the lenses that fit; skip the rest.

| Lens | Questions it raises |
| :--- | :--- |
| Problem | Who has it, how often, what do they do today, what does doing nothing cost? |
| Scope | What is the smallest version that meets the success check? What is out? |
| Users and roles | Who acts, who watches, who is blocked? What does an anonymous or first-time user see? |
| Data | What is the source of truth? Who writes it, who reads it, how long does it live, how is it deleted? |
| Failure | What happens when a dependency is down, slow, wrong or hostile? What is retried, and is it idempotent? |
| Security and privacy | What can an attacker or an unauthorised user do? What personal data is stored, logged or sent out? |
| Reversibility | Which decisions are one-way (public API, data format, vendor, name)? Which are cheap to change? |
| Operations | How is it deployed, observed, rolled back, paid for? Who is on call? |
| Testing | What is the success check as an automated test? What cannot be tested, and how is it checked instead? |
| Sequencing | What must exist first? What can ship alone? What can be built in parallel? |
| Dependencies | Which decisions, people, accounts or vendors does this wait on? |
| Prior art | What does the repo already do for this? What did others build, and why not reuse it? |
