Thirty repetitions in one isolated Linux process with an owner-only temporary fixture, a temporary SQLite journal and the `EgressTests` fake transport.

1. Control: provision, create and read a synthetic known identifier. Expect 200 responses with one row and one read. Files and descriptors settle to a stable set between turns.
2. Acquisition refusal: first attempt to read an absent JSON file with `private_json`. Expect `FileNotFoundError`, no side effects and no additional descriptor.
3. Decoding refusal: read an incomplete JSON document from a real file and return the same incomplete JSON as a fake successful provider create response. Expect the file path to raise `JSONDecodeError` while closing the descriptor. The create method should return 502, call the fake provider once, and add no event to the journal. Keep the prior known row unchanged.
4. Repeat the same defect regression before and after the fix. At the end close the test fixture, delete the directory and compare the live descriptor map with the initial sample.
