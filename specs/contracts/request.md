# Request

- Issue: #23
- Version: 1
- Schema: [request.schema.json](request.schema.json) (JSON Schema 2020-12)
- Related contracts: semantic model and policies (#30), refusal (#24), security invariants (#26)

The agent never writes SQL. It sends a request that names measures, dimensions and filters from the
semantic model. The gateway looks the names up in the model, applies the policy of the session's
purpose and builds the SQL itself.

This contract fixes the format of a request and what makes one valid. It does not say which rows a
valid request returns under a given purpose (#30), how a refusal is worded or which rule identifier
it carries (#24), or what the answer looks like.

## Shape

```json
{
  "measures": ["total_amount", "transaction_count"],
  "dimensions": ["category"],
  "filters": [
    { "dimension": "booked_on", "op": "between", "value": ["2026-01-01", "2026-03-31"] },
    { "dimension": "merchant", "op": "ne", "value": "Internal transfer" }
  ],
  "order_by": [{ "field": "total_amount", "direction": "desc" }],
  "limit": 10
}
```

Reads as: for each category, the total amount and the number of transactions booked in the first
quarter of 2026, excluding internal transfers, the ten largest totals first.

## Fields

A request is a JSON object. Every field is optional, but a request asks for at least one measure or
one dimension. Any other field makes the request invalid.

| Field | Type | Default | Limits |
|---|---|---|---|
| `measures` | array of names | `[]` | 0 to 8, no duplicates |
| `dimensions` | array of names | `[]` | 0 to 4, no duplicates |
| `filters` | array of filters | `[]` | 0 to 8 |
| `order_by` | array of orders | `[]` | 0 to 3, a field at most once |
| `limit` | integer | `100` | 1 to 1000 |

The gateway returns one row per distinct combination of the dimensions, with each measure
aggregated over the rows that pass the filters and the session scope. With no dimension, it returns
one row. With no measure, it returns the distinct combinations of the dimensions.

## Names

A name is a string matching `^[a-z][a-z0-9_]{0,62}$`: lower case snake case, 1 to 63 characters.

- A name in `measures` must be a measure of the model.
- A name in `dimensions` or in a filter's `dimension` must be a dimension of the model.
- A name in `order_by` must be one of the request's own measures or dimensions.

Names are looked up in the model and never reach the SQL: the gateway uses the expression the model
declares for that name. The model keeps measure and dimension names distinct (#30), so a name is
never both.

## Filters

A filter is an object with exactly three fields: `dimension` (a name), `op` and `value`. Filters
combine with AND. A dimension may appear in several filters, and need not be in `dimensions`.

| `op` | `value` | Dimension types | Keeps the rows where the dimension |
|---|---|---|---|
| `eq` | scalar | all | equals the value |
| `ne` | scalar | all | differs from the value |
| `lt`, `lte`, `gt`, `gte` | scalar | number, date | is below, at most, above, at least the value |
| `in` | 1 to 20 distinct scalars | all | equals one of the values |
| `not_in` | 1 to 20 distinct scalars | all | equals none of the values |
| `between` | exactly 2 scalars, low then high | number, date | lies between the two, both included |

A scalar is a JSON string of at most 200 characters or a JSON number. `null`, booleans, objects
and nested arrays are not values.

A filter only narrows the rows that the session already allows. It never widens them.

## Value types

Each dimension has a type in the model: `string`, `number` or `date`. Every value of a filter must
match the type of its dimension.

| Type | A value is | Example |
|---|---|---|
| `string` | a JSON string | `"Groceries"` |
| `number` | a JSON number | `250`, `12.5` |
| `date` | a JSON string `YYYY-MM-DD` that is a real calendar date | `"2026-03-31"` |

There is no coercion: `"250"` is not a number, `250` is not a string, `"2026-3-31"` is not a date.
A value is always sent to the database as a bound parameter, so a string that looks like SQL is just
a string that matches nothing.

## Order and limit

An order is an object with `field` (a name from the request's measures or dimensions) and an
optional `direction`, `asc` (default) or `desc`.

The rows are sorted by the orders in the given sequence, then by every dimension not already
ordered, ascending, in the order of `dimensions`. The same request on the same data always returns
the same rows in the same order.

`limit` caps the number of rows returned. A policy may still return fewer.

## Validation

The gateway validates a request in stages and stops at the first that fails. Each stage has an
outcome class, used by the examples below; the refusal contract (#24) assigns the rule identifier
the agent and the journal see.

| Stage | Outcome class | Fails when |
|---|---|---|
| 1. Schema | `invalid_schema` | the request is not a JSON object, is larger than 256 KiB, or breaks [the schema](request.schema.json) |
| 2. Names | `unknown_name` | a name is not available where it is used (see [Names](#names)) |
| 3. Types | `type_mismatch` | a value does not match the type of its dimension, or the operator does not apply to that type |
| 4. Values | `invalid_value` | a value has the right type but cannot be used: an impossible date, `between` with low above high, a field ordered twice |

A request that passes all four is `valid`. Valid means well formed against the model: the policy of
the session's purpose (#30) may still refuse it or narrow its rows.

The size is checked on the bytes received, before parsing. Any request that passes the schema fits
in 256 KiB when written as compact JSON, escapes included.

## What a request cannot express

- **SQL.** There is no field for SQL or for an expression. A name cannot hold one: `sum(balance)`,
  `accounts.balance` or `category; drop table accounts` do not match the name pattern.
- **Identifiers outside the model.** No table, column, join or schema can be named. The model
  decides which tables and joins a measure or dimension uses.
- **The session.** No field sets or changes the purpose, the subject or the scope of the session.
  They are fixed when the connection opens (#26), and a request that tries to name them is invalid.
- **Other logic.** No OR, no NOT, no nested conditions, no filter on a measure (no HAVING), no
  pattern matching (LIKE, regular expressions, prefixes), no null test.
- **Other computations.** No derived or ad hoc metric, no window, no DISTINCT on its own, no
  subquery, no offset or pagination, no more than one query per request.

Pattern matching is left out on purpose: a prefix filter would let an agent guess a protected value
one character at a time.

## Example model

The examples use this small model. It only illustrates the contract; the real model comes with #30.

| Name | Kind | Type | Meaning |
|---|---|---|---|
| `transaction_count` | measure | | number of transactions |
| `total_amount` | measure | | sum of transaction amounts |
| `account_count` | measure | | number of accounts |
| `total_balance` | measure | | sum of account balances |
| `category` | dimension | string | category of a transaction |
| `merchant` | dimension | string | merchant of a transaction |
| `booked_on` | dimension | date | day a transaction was booked |
| `booked_month` | dimension | string | month a transaction was booked, as `YYYY-MM` |
| `transaction_amount` | dimension | number | amount of one transaction |
| `account_type` | dimension | string | type of an account |

## Examples

Each example has one problem at most, so its outcome does not depend on the order of the checks
within a stage.

### Valid

| ID | Request | Shows |
|---|---|---|
| REQ-V01 | `{"measures": ["transaction_count"]}` | a measure alone: one row |
| REQ-V02 | `{"dimensions": ["category"]}` | a dimension alone: its distinct values |
| REQ-V03 | `{"measures": ["total_amount"], "dimensions": ["category"]}` | a measure grouped by a dimension |
| REQ-V04 | `{"measures": ["transaction_count"], "filters": [{"dimension": "booked_on", "op": "between", "value": ["2026-01-01", "2026-03-31"]}]}` | a date range, both ends included |
| REQ-V05 | `{"measures": ["total_amount"], "filters": [{"dimension": "category", "op": "in", "value": ["Groceries", "Rent"]}]}` | a list of values |
| REQ-V06 | `{"measures": ["transaction_count"], "filters": [{"dimension": "transaction_amount", "op": "gte", "value": 100}, {"dimension": "transaction_amount", "op": "lt", "value": 500}]}` | two filters on one dimension |
| REQ-V07 | `{"measures": ["total_amount"], "dimensions": ["merchant"], "order_by": [{"field": "total_amount", "direction": "desc"}], "limit": 5}` | top five by a measure |
| REQ-V08 | `{"measures": ["total_amount"], "dimensions": ["booked_month"], "filters": [{"dimension": "merchant", "op": "eq", "value": "Acme Market"}]}` | a filter on a dimension that is not grouped |
| REQ-V09 | `{"dimensions": ["category", "merchant", "booked_month", "account_type"], "limit": 1000}` | four dimensions and the highest limit |
| REQ-V10 | `{"measures": ["transaction_count"], "filters": [{"dimension": "merchant", "op": "eq", "value": "' OR '1'='1"}]}` | a value that looks like SQL is only a value |
| REQ-V11 | `{"measures": ["total_amount"], "dimensions": ["category"], "filters": [{"dimension": "category", "op": "not_in", "value": ["Rent"]}, {"dimension": "merchant", "op": "ne", "value": "Internal transfer"}]}` | exclusions |
| REQ-V12 | `{"measures": ["account_count"], "dimensions": ["account_type"], "filters": [], "order_by": [{"field": "account_type"}]}` | empty arrays and the default direction |
| REQ-V13 | `{"measures": ["total_balance"], "limit": 1}` | the lowest limit |

### Invalid

| ID | Request | Outcome | Why |
|---|---|---|---|
| REQ-I01 | `{}` | `invalid_schema` | asks for nothing |
| REQ-I02 | `{"filters": [{"dimension": "category", "op": "eq", "value": "Rent"}]}` | `invalid_schema` | filters without a measure or a dimension |
| REQ-I03 | `["transaction_count"]` | `invalid_schema` | not a JSON object |
| REQ-I04 | `{"sql": "SELECT * FROM customers"}` | `invalid_schema` | raw SQL has no field |
| REQ-I05 | `{"measures": ["transaction_count"], "purpose": "fraud_detection"}` | `invalid_schema` | the purpose cannot be set |
| REQ-I06 | `{"dimensions": ["category"], "session": {"subject_id": 42}}` | `invalid_schema` | the session cannot be set |
| REQ-I07 | `{"measures": ["sum(balance)"]}` | `invalid_schema` | an expression is not a name |
| REQ-I08 | `{"dimensions": ["customers.full_name"]}` | `invalid_schema` | a qualified column is not a name |
| REQ-I09 | `{"dimensions": ["Category"]}` | `invalid_schema` | names are lower case |
| REQ-I10 | `{"measures": ["transaction_count", "transaction_count"]}` | `invalid_schema` | duplicate measure |
| REQ-I11 | `{"measures": ["transaction_count"], "filters": [{"dimension": "merchant", "op": "like", "value": "Ac%"}]}` | `invalid_schema` | no pattern matching |
| REQ-I12 | `{"measures": ["transaction_count"], "filters": [{"or": [{"dimension": "category", "op": "eq", "value": "Rent"}, {"dimension": "category", "op": "eq", "value": "Groceries"}]}]}` | `invalid_schema` | no OR |
| REQ-I13 | `{"measures": ["transaction_count"], "filters": [{"dimension": "booked_on", "op": "between", "value": ["2026-01-01"]}]}` | `invalid_schema` | `between` takes two values |
| REQ-I14 | `{"measures": ["transaction_count"], "filters": [{"dimension": "category", "op": "in", "value": []}]}` | `invalid_schema` | `in` takes at least one value |
| REQ-I15 | `{"measures": ["transaction_count"], "filters": [{"dimension": "merchant", "op": "eq", "value": null}]}` | `invalid_schema` | `null` is not a value |
| REQ-I16 | `{"measures": ["transaction_count"], "filters": [{"dimension": "merchant", "op": "eq", "value": true}]}` | `invalid_schema` | a boolean is not a value |
| REQ-I17 | `{"measures": ["transaction_count"], "filters": [{"dimension": "merchant", "op": "eq", "value": "<201 times the letter a>"}]}` | `invalid_schema` | a string value is at most 200 characters |
| REQ-I18 | `{"measures": ["transaction_count"], "limit": 1001}` | `invalid_schema` | above the highest limit |
| REQ-I19 | `{"measures": ["transaction_count"], "limit": "10"}` | `invalid_schema` | the limit is an integer, not a string |
| REQ-I20 | `{"dimensions": ["full_name"]}` | `unknown_name` | not a dimension of the model |
| REQ-I21 | `{"measures": ["total_salary"]}` | `unknown_name` | not a measure of the model |
| REQ-I22 | `{"dimensions": ["total_amount"]}` | `unknown_name` | a measure used as a dimension |
| REQ-I23 | `{"measures": ["transaction_count"], "dimensions": ["category"], "filters": [{"dimension": "total_amount", "op": "gt", "value": 1000}]}` | `unknown_name` | a filter on a measure (HAVING) |
| REQ-I24 | `{"measures": ["total_amount"], "dimensions": ["category"], "order_by": [{"field": "merchant"}]}` | `unknown_name` | ordered by a field the request does not ask for |
| REQ-I25 | `{"measures": ["transaction_count"], "filters": [{"dimension": "category", "op": "eq", "value": 12}]}` | `type_mismatch` | a number for a string dimension |
| REQ-I26 | `{"measures": ["transaction_count"], "filters": [{"dimension": "transaction_amount", "op": "gt", "value": "100"}]}` | `type_mismatch` | a string for a number dimension |
| REQ-I27 | `{"measures": ["transaction_count"], "filters": [{"dimension": "booked_on", "op": "eq", "value": "March 2026"}]}` | `type_mismatch` | not a `YYYY-MM-DD` date |
| REQ-I28 | `{"measures": ["transaction_count"], "filters": [{"dimension": "merchant", "op": "gt", "value": "M"}]}` | `type_mismatch` | no ordering comparison on a string dimension |
| REQ-I29 | `{"measures": ["transaction_count"], "filters": [{"dimension": "category", "op": "in", "value": ["Rent", 12]}]}` | `type_mismatch` | one value of the list has the wrong type |
| REQ-I30 | `{"measures": ["transaction_count"], "filters": [{"dimension": "booked_on", "op": "eq", "value": "2026-02-30"}]}` | `invalid_value` | not a real calendar date |
| REQ-I31 | `{"measures": ["transaction_count"], "filters": [{"dimension": "transaction_amount", "op": "between", "value": [500, 100]}]}` | `invalid_value` | low above high |
| REQ-I32 | `{"measures": ["total_amount"], "dimensions": ["category"], "order_by": [{"field": "total_amount", "direction": "desc"}, {"field": "total_amount"}]}` | `invalid_value` | the same field ordered twice |
