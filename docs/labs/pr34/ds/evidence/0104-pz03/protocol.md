Bounded local delivery-result stream

- Transport is a Unix socket pair inherited by one forked child. No listener or external network is involved. Both processes close their unused endpoint immediately.
- Each record is a 4-byte unsigned big-endian size followed by exactly that many UTF-8 bytes containing one JSON object. The receiver caps each read at 3 bytes for repeatable fragmentation. Payloads are 1–256 bytes.
- EOF before a header is normal. EOF inside a header or body rejects the incomplete frame. A size outside the range is rejected before receiving the body. An invalid JSON object rejects that frame and ends the session.
- The sender half-closes its write side and waits for EOF. The receiver closes its sole endpoint after handling the stream. If the receiver closes first, the next write after observed EOF fails immediately. Previously completed frames are counted, but a rejected frame is never published.

Predictions for the resource experiment

1. Both fixtures are open during the working sample; successful closure removes their file descriptors before the final live sample.
2. The normal session receives two objects in order. Oversize and truncated sessions produce zero objects. Early receiver closure produces a failed write.
3. Atomic publication replaces the prior result only after the staging file is flushed and closed. Open failure, work failure and early return must preserve the prior result, leave no staging file and restore the descriptor count.
