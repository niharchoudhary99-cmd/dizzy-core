# Dizzy cloud run (client account)

This is the instruction the Dizzy routine runs with. The routine's prompt only says: "Follow DIZZY.md in the repo."

0. Only Dizzy's dispatcher starts real runs: its trigger text starts with "Waiting work:". If yours doesn't, stop
   now (no start.sh, no messages).
1. `bash start.sh` (it fetches the latest Dizzy core into `~/Documents/distribution-engine-core` and starts it; takes
   1 to 3 minutes). If it fails, stop: there is nothing to run without it.
2. Then follow `~/Documents/distribution-engine-core/cloud/RUN.md` from step 2, from that folder.
   It tells you to read `cloud/CLIENT.md` first, because this is a client account.
