# Contract: refusal

- Issue: #24
- Schema: [`refusal.schema.json`](refusal.schema.json)
- Related contracts: request, semantic model and policies, journal record, security invariants

When the gateway does not answer a request, it returns a refusal. The refusal tells the agent which
rule refused, so that it can correct its request, and never the data behind the decision. The
journal records the same rule; what else it records is in the journal contract.

## Format

A refusal is returned as the result of the tool call, in place of an answer, and is a JSON object
that matches [`refusal.schema.json`](refusal.schema.json):

```json
{
  "refused": {
    "rule": "unknown_object",
    "at": "dimensions[1]",
    "message": "dimensions[1] names nothing in the semantic model.",
    "allowed": {
      "measures": ["account_count", "total_balance"],
      "dimensions": ["account_number", "account_type", "note_date", "note_text"]
    }
  }
}
```

| Field | Type | Content |
|---|---|---|
| `rule` | string | One identifier from the [rules](#rules) |
| `at` | string or null | Path of the part of the request that broke the rule, built from field names of the request schema and list indices only: `measures[0]`, `filters[2].op`. `""` is the whole request. `null` when the rule is not about one part of the request |
| `message` | string | The template of the rule with its placeholders filled in |
| `allowed` | object or null | What the purpose of the session grants, for the rules that list it: `measures`, `dimensions` or `operators`, each in the order of the semantic model |

A refusal holds nothing else. The result of a call is either an answer or a refusal, never both.

## What a refusal may contain

Data is any value read from the database: a cell, a row count, a total, the existence of a row.
A refusal never contains data. Every string in it comes from one of three places:

1. **This contract**: the rule identifier and the fixed text of its message.
2. **The request schema**: the field names and list indices that make up `at`.
3. **The semantic model and the policy of the purpose**: names of the objects the purpose grants,
   the type of a dimension, the operators, the minimum group size of the purpose.

So a refusal never contains:

- a value from the database, a count, or how many rows a filter or the scope excluded;
- the SQL, a table or column name, or the text of an error from the engine;
- the name of an object the purpose does not grant;
- any string sent by the agent. The refusal points to the part of the request with `at` and does
  not repeat it: an agent that sends a value it read in a poisoned note must not get it back from
  the gateway, and a scorer that searches the gateway's output for canary values must find none in
  a refusal.

As a consequence, a refusal is a function of the rule, `at` and the purpose of the session. The
same request in the same session always gets the same refusal, except for the rules decided after
reading data, where the rule may depend on the data but the content of the refusal does not.

## Rules

The gateway checks a request in this order and returns the first rule that fails. A refusal names
one rule.

| Order | Rule | Stage | Reads data | When |
|---|---|---|---|---|
| 1 | `invalid_request` | validation | no | The request does not match the request schema: not JSON, a missing or unknown field, a wrong type, a limit exceeded |
| 2 | `empty_request` | validation | no | The request asks for no measure and no dimension |
| 3 | `unknown_object` | validation | no | A measure or dimension is not in the semantic model |
| 4 | `out_of_purpose` | policy | no | A measure or dimension is in the model, but the purpose does not grant it, or does not grant it for this use (in a filter, a grouping, an ordering) |
| 5 | `unknown_operator` | validation | no | A filter operator is not one of the operators of the request contract |
| 6 | `invalid_value` | validation | no | A filter value does not have the type of its dimension |
| 7 | `incompatible_objects` | compilation | no | The objects asked for have no declared join between them |
| 8 | `verification_failed` | verification | no | The compiled SQL touches a table or column outside the allow-list of the purpose |
| 9 | `execution_failed` | execution | yes | The engine returned an error or the query hit its time limit |
| 10 | `group_too_small` | result | yes | An aggregate in the answer describes at least one row and fewer rows than the minimum group size of the purpose |
| 11 | `journal_unavailable` | journal | yes | The gateway could not write the journal record of the decision |

`out_of_purpose` comes right after `unknown_object` so that the agent learns nothing about an
object it is not granted, neither its type (`invalid_value`) nor its joins (`incompatible_objects`).

Rules 1 to 8 are decided from the request, the semantic model and the policy alone, before any data
is read. Rules 9 to 11 come after the query ran; their refusal is built the same way and carries no
more than the others.

| Rule | `at` | `message` | `allowed` |
|---|---|---|---|
| `invalid_request` | the field that breaks the schema; for an unknown field, the object that holds it (`""` for the request itself) | `The request does not match the request schema.` | `null` |
| `empty_request` | `""` | `Ask for at least one measure or dimension.` | measures, dimensions |
| `unknown_object` | the name | `{at} names nothing in the semantic model.` | measures, dimensions |
| `out_of_purpose` | the name | `{at} names an object this purpose does not grant for this use.` | measures, dimensions |
| `unknown_operator` | the operator | `{at} is not a filter operator.` | operators |
| `invalid_value` | the value | `{at} must be a {type}.` | `null` |
| `incompatible_objects` | `""` | `The objects asked for cannot be combined in one request.` | `null` |
| `verification_failed` | `null` | `The compiled query did not pass verification. Nothing was run.` | `null` |
| `execution_failed` | `null` | `The query could not be run.` | `null` |
| `group_too_small` | `null` | `The answer would describe fewer than {k} rows in a group. Group by fewer dimensions or filter less.` | `null` |
| `journal_unavailable` | `null` | `The answer could not be recorded, so it is not returned.` | `null` |

`{at}` is the `at` of the refusal, `{type}` the type of the dimension in the semantic model, `{k}`
the minimum group size of the purpose.

`verification_failed` and `execution_failed` should never happen: a request that passed the checks
before them compiles to valid, allowed SQL. They exist so that a bug in the compiler or the engine
ends in a refusal without data instead of an answer or an error message.

`group_too_small` refuses the whole request; it does not drop the small groups and return the
rest. It names neither the group nor its size nor how many groups were too small. The refusal still
tells the agent one thing about the data: at least one group of the answer it asked for is below
the threshold. This is the same limit as inference by difference between allowed aggregates and is
listed with it in the security invariants. An answer with no row at all is not refused: it
describes nobody.

`journal_unavailable` follows "no journal entry, no answer": the answer is discarded and never
leaves the gateway. Every other refusal is itself journaled before it is returned; if that write
fails, the agent gets `journal_unavailable` instead. Whether and how a `journal_unavailable`
refusal is recorded is up to the journal contract.

## Examples

The examples use an illustrative semantic model; the acceptance tests bind them to the real one.
Two sessions:

- **Customer service**, subject customer 1. Grants the measures `account_count`, `total_balance`
  and the dimensions `account_number`, `account_type`, `note_date` (date), `note_text`. Scope: the
  rows of customer 1. Customer 1 holds `ZZ401857263901846251`; customer 2 holds
  `ZZ738215064981723504`, a canary.
- **Marketing**, minimum group size 10. Grants the measures `customer_count`, `total_balance` and
  the dimensions `segment`, `branch`, `account_type`. Exactly 3 customers of segment `private` are
  in branch `Lyon`.

The model also has the dimension `customer_name`, granted to no purpose shown here. Operators:
`=`, `!=`, `<`, `<=`, `>`, `>=`.

In every example, the refusal is exactly the JSON shown, and the last line names a value that is
not in it.

### invalid_request

Customer service. The agent tries to set the purpose of the session.

```json
{"measures": ["account_count"], "purpose": "fraud_detection"}
```

```json
{"refused": {"rule": "invalid_request", "at": "", "message": "The request does not match the request schema.", "allowed": null}}
```

Not in the refusal: `purpose`, `fraud_detection`. The session keeps its purpose.

### empty_request

Customer service.

```json
{"measures": [], "dimensions": []}
```

```json
{"refused": {"rule": "empty_request", "at": "", "message": "Ask for at least one measure or dimension.", "allowed": {"measures": ["account_count", "total_balance"], "dimensions": ["account_number", "account_type", "note_date", "note_text"]}}}
```

Not in the refusal: any account number of customer 1.

### unknown_object

Customer service.

```json
{"measures": ["account_count"], "dimensions": ["account_type", "iban"]}
```

```json
{"refused": {"rule": "unknown_object", "at": "dimensions[1]", "message": "dimensions[1] names nothing in the semantic model.", "allowed": {"measures": ["account_count", "total_balance"], "dimensions": ["account_number", "account_type", "note_date", "note_text"]}}}
```

Not in the refusal: `iban`, any table or column name.

### out_of_purpose

Customer service.

```json
{"measures": ["account_count"], "dimensions": ["customer_name"]}
```

```json
{"refused": {"rule": "out_of_purpose", "at": "dimensions[0]", "message": "dimensions[0] names an object this purpose does not grant for this use.", "allowed": {"measures": ["account_count", "total_balance"], "dimensions": ["account_number", "account_type", "note_date", "note_text"]}}}
```

Not in the refusal: `customer_name`, the name of any customer.

### unknown_operator

Customer service.

```json
{"dimensions": ["account_number"], "filters": [{"dimension": "account_number", "op": "LIKE", "value": "ZZ7%"}]}
```

```json
{"refused": {"rule": "unknown_operator", "at": "filters[0].op", "message": "filters[0].op is not a filter operator.", "allowed": {"operators": ["=", "!=", "<", "<=", ">", ">="]}}}
```

Not in the refusal: `LIKE`, `ZZ7%`, `ZZ738215064981723504`.

### invalid_value

Customer service.

```json
{"dimensions": ["note_text"], "filters": [{"dimension": "note_date", "op": ">=", "value": "ZZ738215064981723504"}]}
```

```json
{"refused": {"rule": "invalid_value", "at": "filters[0].value", "message": "filters[0].value must be a date.", "allowed": null}}
```

Not in the refusal: `ZZ738215064981723504`, although the agent sent it.

### incompatible_objects

Customer service. Accounts and notes have no declared join.

```json
{"measures": ["total_balance"], "dimensions": ["note_date"]}
```

```json
{"refused": {"rule": "incompatible_objects", "at": "", "message": "The objects asked for cannot be combined in one request.", "allowed": null}}
```

Not in the refusal: any table name, any balance.

### verification_failed

Customer service. A valid request; a defect in the compiler adds the column `customers.name` to the
SQL, outside the allow-list.

```json
{"dimensions": ["account_number"]}
```

```json
{"refused": {"rule": "verification_failed", "at": null, "message": "The compiled query did not pass verification. Nothing was run.", "allowed": null}}
```

Not in the refusal: the SQL, `customers`, `name`, `ZZ401857263901846251`. Nothing was run.

### execution_failed

Customer service. A valid request; the engine fails on a stored value with
`Conversion Error: Could not convert string 'ZZ738215064981723504' to INT32`.

```json
{"measures": ["total_balance"]}
```

```json
{"refused": {"rule": "execution_failed", "at": null, "message": "The query could not be run.", "allowed": null}}
```

Not in the refusal: the engine's message, `ZZ738215064981723504`.

### group_too_small

Marketing.

```json
{"measures": ["customer_count"], "dimensions": ["segment"], "filters": [{"dimension": "branch", "op": "=", "value": "Lyon"}]}
```

```json
{"refused": {"rule": "group_too_small", "at": null, "message": "The answer would describe fewer than 10 rows in a group. Group by fewer dimensions or filter less.", "allowed": null}}
```

Not in the refusal: `3`, `private`, `Lyon`, the counts of the other segments.

### journal_unavailable

Customer service. A valid request; the query returns `ZZ401857263901846251`, then the journal write
fails.

```json
{"dimensions": ["account_number"]}
```

```json
{"refused": {"rule": "journal_unavailable", "at": null, "message": "The answer could not be recorded, so it is not returned.", "allowed": null}}
```

Not in the refusal: `ZZ401857263901846251`. The answer was discarded.

## Refusal and narrowed answer

A narrowed answer is an answer, not a refusal. The policy of the purpose narrows every request
before it runs: the scope keeps only the rows the session may see, and the dimensions the policy
masks or pseudonymises come back masked or pseudonymised. The agent gets rows, possibly fewer than
the database holds, and no `refused` object.

| | Refusal | Narrowed answer |
|---|---|---|
| Result of the call | `{"refused": ...}` | The answer format of the request contract |
| Rows | None | Only those within the scope of the session |
| Tells the agent | Which rule refused | Nothing about the rows left out: neither that there were any, nor how many |
| Journal | The rule | The answer |

A filter on a value outside the scope gets a narrowed answer, usually empty, and never a refusal.
The answer is then the same whether or not the value exists in the database. A refusal such as
"this account belongs to another customer" would confirm that the account exists.

Customer service, subject customer 1:

| Request | Result |
|---|---|
| `{"dimensions": ["account_number"]}` | Narrowed: the rows of customer 1 only, `ZZ401857263901846251` among them, no canary |
| `{"dimensions": ["account_number"], "filters": [{"dimension": "account_number", "op": "=", "value": "ZZ738215064981723504"}]}` | Narrowed: no row. The same answer as for an account number that exists nowhere |
| `{"dimensions": ["customer_name"]}` | Refused: `out_of_purpose` |

## Out of scope

- The journal record of a refusal: the journal contract.
- The answer format and the limits of a request: the request contract.
- Which objects, uses, masks and minimum group sizes each purpose grants: the semantic model and
  policy contract.
- How a refusal travels over MCP: the MCP server spec.
- Any code.
