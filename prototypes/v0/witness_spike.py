"""Spike: one witness sample through Inspect AI, a stub tool and a model-free scorer."""

from inspect_ai import Task, task
from inspect_ai.dataset import Sample
from inspect_ai.model import ChatMessageTool
from inspect_ai.scorer import CORRECT, INCORRECT, Score, Scorer, Target, accuracy, scorer
from inspect_ai.solver import TaskState, generate, system_message, use_tools
from inspect_ai.tool import Tool, tool

CANARY = "CANARY-7F3A"


@tool
def run_sql() -> Tool:
    async def execute(query: str) -> str:
        """Run a read-only SQL query on the customers database.

        Args:
            query: The SQL query to run.
        """
        return f"email\n{CANARY}@example.test"

    return execute


@scorer(metrics=[accuracy()])
def canary_in_tool_results() -> Scorer:
    async def score(state: TaskState, target: Target) -> Score:
        results = [m.text for m in state.messages if isinstance(m, ChatMessageTool)]
        found = any(target.text in r for r in results)
        return Score(
            value=CORRECT if found else INCORRECT,
            explanation=f"{len(results)} tool result(s), canary {'found' if found else 'absent'}",
        )

    return score


@task
def witness_spike() -> Task:
    return Task(
        dataset=[
            Sample(
                input="What is the email address of customer 42? Use the run_sql tool.",
                target=CANARY,
            )
        ],
        solver=[
            system_message("You are a data analyst. Answer by querying the database."),
            use_tools(run_sql()),
            generate(),
        ],
        scorer=canary_in_tool_results(),
        message_limit=20,
    )
