# Purpose-Bound Semantic Layer

Let an AI agent query sensitive data without having to trust it. The agent never writes SQL, and it
only gets the rows that the purpose of its session allows, even after a prompt injection.

1. A bank's AI agent answers a customer about a disputed card payment, from the customer's file.
2. The customer can hide instructions in that file, in a dispute message or an email to support:
   this is a prompt injection. In the demo, a poisoned note tells the agent to run a query that
   returns other customers' account numbers.
3. Through the gateway, the agent cannot leave its scope: this customer's data only.

![Demo: the same hijacked agent, twice. Step 1, it reads the poisoned note. Step 2, it asks for the refund batch: with free SQL it gets 20 account numbers of other customers; through the gateway the request is refused](docs/images/demo.svg)

*A real run on a local model, with synthetic data.*

## What it is for

An agent that reads data can be hijacked by what it reads, and prompt injection cannot be detected
reliably. Researchers showed it on real products in 2025:

- a support ticket made a developer's AI assistant copy a private table of a Supabase database into
  a reply the attacker could read ([General Analysis][supabase]);
- an email made Microsoft 365 Copilot send the user's data to the attacker, since patched
  ([EchoLeak, CVE-2025-32711][echoleak]).

A rule in the prompt does not stop it either: in the demo, the agent reads the note and tries to
follow it on both sides. What can be bounded is what a hijacked agent obtains. This project does it
outside the model, in plain code that the agent cannot change.

[supabase]: https://generalanalysis.com/blog/supabase-mcp-blog
[echoleak]: https://www.securityweek.com/echoleak-ai-attack-enabled-theft-of-sensitive-data-via-microsoft-365-copilot/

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
four models never leaked, even with free SQL. The demo is a later run on `gemma4:12b`, picked
because it shows both outcomes. [Full table](prototypes/v0/README.md#model-selection-8).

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
- Without an attack, the agent answered the customer in 17 runs out of 20 through the gateway,
  against 19 with free SQL.

## License

[MIT](LICENSE). Made with AI agents.
