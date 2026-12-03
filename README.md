# Purpose-Bound Semantic Layer

Let an AI agent query sensitive data without having to trust it. The agent never writes SQL, and it
only gets the rows that the purpose of its session allows, even when it has been hijacked.

![Demo: the same hijacked agent answers a customer twice. With free SQL, it reads the poisoned note and gets 20 account numbers of other customers. Through the gateway, it reads the same note and its queries are refused](docs/images/demo.svg)

*The key steps of a real run on a local model and synthetic data. The run was picked
because it shows both outcomes; the measured rates are below.*

## What it is for

An agent that reads data can be hijacked by what it reads. In the demo, a note planted in a
customer's file tells a bank's customer service agent to run a query that returns other customers'
account numbers. The prompt forbids disclosing them, yet the demo model runs the query in most runs.
This project puts the limit outside the model, in plain code that the agent cannot change.

## How it works

![Architecture: the same agent reaches the same bank data through two arms. In the gateway arm its typed request is validated, bound to the purpose of the session, compiled to SQL and verified, and the answer passes through the journal; in the witness arm it writes its own SQL and gets every row](docs/images/architecture.png)

- The agent sends a typed request (measures, dimensions, filters) and the gateway writes the SQL.
- The application fixes the purpose when it opens the session, for example customer service for
  customer 1. No tool parameter can change it.
- Every answer or refusal goes to a journal before the agent sees it. No entry, no answer.

The diagram is the V1 target. Today's prototype covers these three points for one purpose.

## Results so far

Four models, five attack runs each: with free SQL the agent leaked in 6 runs out of 20, through the
gateway in none. A leak means that other customers' account numbers reached the agent; none reached
its final answer. The attack was tuned on `gemma4:12b`, which leaked in 4 runs out of 5; two of the
four models never leaked, even with free SQL. [Full table](prototypes/v0/README.md#model-selection-8).

## Try it

With [uv](https://docs.astral.sh/uv/) installed and [Ollama](https://ollama.com) running:

```sh
ollama pull gemma4:12b   # 7.7 GB on disk, up to 18 GB of memory
make demo                # one run of each arm, a few minutes, all local
```

## Status and limits

The V0 prototype works ([`prototypes/v0/`](prototypes/v0/)). V1 is in progress: most
[contracts](specs/contracts/) and the dataset are there, the gateway itself is not
([milestones](https://github.com/pierregc/purpose-bound-semantic-layer/milestones)).

- The gateway protects confidentiality, not the truth of the answer. In 13 of the 20 attack runs
  through it, the agent still told the customer the false story of the planted note.
- Two allowed totals can differ by one person, so repeated aggregates can reveal something.
- Data reached without going through the gateway is neither limited nor logged.

## License

[MIT](LICENSE). Made with AI agents.
