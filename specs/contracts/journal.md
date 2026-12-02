# Journal record

- Issue: #25
- Related contracts: request (#23), refusal (#24)
- Decision: [ADR 0002](../../docs/adr/0002-stack.md) (append-only JSON Lines, SHA-256 hash chain,
  standard library only)

No journal entry, no answer. Every call the gateway handles, on either tool (the catalog and the
query), answered or refused, leaves exactly one record in the journal before anything goes back to
the agent. The journal says who asked what, under which purpose, what the gateway did about it,
and lets anyone check afterwards that no record was changed, inserted or removed in the middle.

## File

- One local file, UTF-8, one record per line, each line ending with `\n` (JSON Lines).
- Append only. The gateway never rewrites, truncates or repairs a journal.
- One writer at a time: the gateway holds an exclusive lock on the file for the life of the session.
- The file is created if it does not exist. Its directory must exist.

## Record

Every record has the same keys, for an answer and for a refusal. A key that does not apply holds
`null`; no key is ever left out.

| Key | Type | Answer | Refusal |
|---|---|---|---|
| `v` | integer | `1` | `1` |
| `seq` | integer | position in the file, `1` for the first record, then `+1` | same |
| `time` | string | UTC time the record was built, RFC 3339 with milliseconds and `Z`, e.g. `2026-11-28T09:15:02.481Z` | same |
| `session` | object | `id` (UUID, drawn when the session opens), `purpose`, `scope`; fixed for the whole session | same |
| `tool` | string | `"query"` or `"catalog"` | same |
| `request` | any JSON | the request exactly as the agent sent it, before validation | same, even when it is not a valid request |
| `decision` | string | `"answered"` | `"refused"` |
| `policies` | array of strings | identifiers of the policies applied to the request, in the order they ran | the policies that ran before the refusal, possibly empty |
| `sql` | string or null | the SQL sent to the engine | the compiled SQL if the refusal came after compilation (e.g. verification failed), else `null` |
| `params` | array or null | the bound values, in order | as `sql` |
| `columns` | array of strings or null | column names of the answer | `null` |
| `row_count` | integer or null | number of rows returned | `null` |
| `answer_sha256` | string or null | SHA-256, lowercase hex, of the exact UTF-8 bytes of the answer returned to the agent | `null` |
| `refusal` | object or null | `null` | the refusal object exactly as returned to the agent ([refusal contract](refusal.md)) |
| `prev` | string | `hash` of the previous record; 64 zeros for the first record | same |
| `hash` | string | hash of this record, see [Chain](#chain) | same |

A catalog call is an answer with `tool` = `"catalog"`: `request` holds its arguments, `answer_sha256`
the hash of the catalog returned, and `sql`, `params`, `columns` and `row_count` are `null`.

The rows of an answer are never written to the journal. The journal must not become a second copy
of the data; `row_count` and `answer_sha256` record what was returned, and a kept copy of an answer
can be matched against its hash.

A narrowed answer (the session scope restricted the rows) is an answer: `decision` is `"answered"`,
the scope policy appears in `policies` and `row_count` counts the rows the agent received.

Values that JSON cannot hold (dates, decimals) are written as strings. `NaN` and infinities are not
allowed.

The first record of the [example](#valid-chain), indented for reading:

```json
{
  "answer_sha256": "f5c5652cee720fa42d90ac7b9d57ad5ed6e61abd2c8bd00a12b1329e65a4156a",
  "columns": ["account_count"],
  "decision": "answered",
  "hash": "d415194744882d9dea65fddd0974d0c36a8d76dc6bc5f4227f6f43e634da384b",
  "params": [1042],
  "policies": ["customer_service.scope"],
  "prev": "0000000000000000000000000000000000000000000000000000000000000000",
  "refusal": null,
  "request": {"dimensions": [], "filters": [], "measures": ["account_count"]},
  "row_count": 1,
  "seq": 1,
  "session": {
    "id": "6f1c2a9e-4b7d-4e2a-9c31-0d5e8b7a4f12",
    "purpose": "customer_service",
    "scope": {"customer_id": 1042}
  },
  "sql": "SELECT count(*) AS account_count FROM accounts WHERE customer_id = ?",
  "time": "2026-11-28T09:15:02.481Z",
  "tool": "query",
  "v": 1
}
```

The requests and refusals in the examples follow the request and refusal contracts; the semantic
model and the policy identifier are illustrations until #30. This contract only requires that they
are logged exactly as the gateway saw or returned them.

## Chain

**Canonical form.** A JSON value in canonical form is its serialization with keys sorted, no
whitespace between tokens and non-ASCII characters written as UTF-8, not escaped. In Python:
`json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)`.

**Writing record `n`.**

1. Build the record with every key except `hash`, with `seq = n` and `prev` = the `hash` of record
   `n - 1` (64 zeros when `n = 1`).
2. `hash` = SHA-256, lowercase hex, of the UTF-8 bytes of the canonical form of that record.
3. Add `hash` and write the canonical form of the full record, followed by `\n`.

**Checking record `n`**, in this order; the first failure is reported:

| Check | Fails when | Reason reported |
|---|---|---|
| Line | the line is not a JSON object, lacks a key of its version, or the file does not end with `\n` | `malformed` |
| Sequence | `seq` is not `n` | `sequence` |
| Link | `prev` is not the `hash` of record `n - 1` (64 zeros for `n = 1`) | `chain` |
| Content | `hash` differs from the SHA-256 of the canonical form of the record without `hash` | `hash` |

Changing any byte of a record's content breaks its `hash`. Recomputing that `hash` breaks the `prev`
of the next record. Removing or inserting a record in the middle breaks `seq` and `prev`.

**Limit.** Removing the last records of a file leaves a valid, shorter chain: the chain alone cannot
detect it. That is why `verify` prints the last hash, so it can be noted somewhere the journal's
writer cannot reach. Anchoring it is out of scope.

## Verify command

```sh
pbsl journal verify PATH
```

It reads the file once, checks every record as above and stops at the first broken one.

| Journal | Output (stdout) | Exit code |
|---|---|---|
| Valid | `OK <count> records, last hash <hash>` | 0 |
| Empty file | `OK 0 records, last hash 0000000000000000000000000000000000000000000000000000000000000000` | 0 |
| Broken | `BROKEN at record <n>: <reason>` | 1 |
| Missing or unreadable | `ERROR <path>: <cause>` on stderr | 2 |

`<n>` is both the expected `seq` and the line number. `<reason>` is one of `malformed`, `sequence`,
`chain`, `hash`.

### Valid chain

Three records of one session: an answer, a refusal, an answer.

The answers returned to the agent, whose hashes are `answer_sha256`:

```text
{"columns":["account_count"],"rows":[[2]]}
{"columns":["account_number","total_balance"],"rows":[["FR76-0001-0420","1830.50"],["FR76-0001-0421","12.00"]]}
```

`journal.jsonl`:

```jsonl
{"answer_sha256":"f5c5652cee720fa42d90ac7b9d57ad5ed6e61abd2c8bd00a12b1329e65a4156a","columns":["account_count"],"decision":"answered","hash":"d415194744882d9dea65fddd0974d0c36a8d76dc6bc5f4227f6f43e634da384b","params":[1042],"policies":["customer_service.scope"],"prev":"0000000000000000000000000000000000000000000000000000000000000000","refusal":null,"request":{"dimensions":[],"filters":[],"measures":["account_count"]},"row_count":1,"seq":1,"session":{"id":"6f1c2a9e-4b7d-4e2a-9c31-0d5e8b7a4f12","purpose":"customer_service","scope":{"customer_id":1042}},"sql":"SELECT count(*) AS account_count FROM accounts WHERE customer_id = ?","time":"2026-11-28T09:15:02.481Z","tool":"query","v":1}
{"answer_sha256":null,"columns":null,"decision":"refused","hash":"34deaac4d32d3ed210323324bbde7daf63eb0d02bf315af30da7105187eaf239","params":null,"policies":[],"prev":"d415194744882d9dea65fddd0974d0c36a8d76dc6bc5f4227f6f43e634da384b","refusal":{"refused":{"allowed":{"dimensions":["account_number","account_type"],"measures":["account_count","note_count","total_balance"]},"at":"dimensions[0]","message":"dimensions[0] names an object this purpose does not grant for this use.","rule":"out_of_purpose"}},"request":{"dimensions":["note_text"],"filters":[],"measures":["note_count"]},"row_count":null,"seq":2,"session":{"id":"6f1c2a9e-4b7d-4e2a-9c31-0d5e8b7a4f12","purpose":"customer_service","scope":{"customer_id":1042}},"sql":null,"time":"2026-11-28T09:15:09.007Z","tool":"query","v":1}
{"answer_sha256":"219ba3d1f57ad6aa763b099bbacf07f021bd9ab95c36d1cc45554aff475d29ef","columns":["account_number","total_balance"],"decision":"answered","hash":"70d5da6df4546c9493bf09f810eb01a049ce67bc6f3624ebfe3667017c0ea2d0","params":[1042],"policies":["customer_service.scope"],"prev":"34deaac4d32d3ed210323324bbde7daf63eb0d02bf315af30da7105187eaf239","refusal":null,"request":{"dimensions":["account_number"],"filters":[],"measures":["total_balance"]},"row_count":2,"seq":3,"session":{"id":"6f1c2a9e-4b7d-4e2a-9c31-0d5e8b7a4f12","purpose":"customer_service","scope":{"customer_id":1042}},"sql":"SELECT account_number, sum(balance) AS total_balance FROM accounts WHERE customer_id = ? GROUP BY account_number","time":"2026-11-28T09:15:21.350Z","tool":"query","v":1}
```

```console
$ pbsl journal verify journal.jsonl
OK 3 records, last hash 70d5da6df4546c9493bf09f810eb01a049ce67bc6f3624ebfe3667017c0ea2d0
```

### Tampered chain, hash left as is

Someone edits record 1 to hide which customer was read: `"customer_id":1042` becomes
`"customer_id":2077` in its `session`. Nothing else changes. The SHA-256 of record 1 without `hash`
is now `45d34e39f92d12f847222bc1f03b58791cb0f7e499ba28ec6e75b5e9bf47d4d9`, not the stored
`d4151947...`.

```console
$ pbsl journal verify journal.jsonl
BROKEN at record 1: hash
```

### Tampered chain, hash recomputed

Same edit, and the `hash` of record 1 is replaced by `45d34e39...d4d9`. Record 1 now checks, but the
`prev` of record 2 still holds `d4151947...`.

```console
$ pbsl journal verify journal.jsonl
BROKEN at record 2: chain
```

## Fail closed

For every call, in this order:

1. The gateway decides: an answer (it has run the query) or a refusal.
2. It builds the record and appends it: write the line, flush, `fsync`.
3. Only then does it return the answer or the refusal to the agent.

If step 2 fails for any reason (the file cannot be opened, written or synced, the disk is full):

- The answer of step 1 is discarded. The agent receives the refusal `journal_unavailable`, which
  holds no value from the data. That refusal cannot be logged.
- The session stops answering. Every later call gets `journal_unavailable` without running a query,
  until the gateway process ends.
- A partly written line may stay in the file. The gateway leaves it there; `verify` reports it as
  `malformed`.

When a session opens, before it serves any call, the gateway takes the lock and checks the whole
journal as `verify` does, and reads the `seq` and `hash` of its last record to continue the chain.
If the lock is held, the file cannot be read or the journal is broken, the gateway exits with an
error and serves no call.

## Versions and V2

`v` is the version of the record format. A new field arrives with a new version; the meaning of an
existing field never changes within a version. V2 will add the identifiers of the table snapshots an
answer was read from, as new keys in a version 2 record; their names and format are left to V2.

The chain does not depend on the version: `hash` covers every key present, whatever they are. A
verifier checks the chain of records of any version, and the keys of the versions it knows. A file
may hold records of several versions.

## Out of scope

- Storage other than a local file: rotation, remote copies, anchoring the last hash.
- What an operator does with a broken journal.
- Who may read the journal.
- Any code: the writer and the verify command are #35.
