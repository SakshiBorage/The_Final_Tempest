"""
The tool-calling loop for the Analyst Assistant Bot.

The LLM never computes or invents a number - it only decides which of the 4
tools (tools.py) to call and with what arguments, reads back the REAL result
Python produced, and either calls another tool or writes the final answer.
Temperature 0, same discipline as classification/summary generation.

Tool argument enums (category/sentiment/urgency) are pulled directly from
taxonomy.py/schemas.py - the real closed sets - so the LLM structurally
cannot pass a value that doesn't exist.
"""

import json
from datetime import datetime

from classifier import client
from config import LLM_MODEL
from schemas import Sentiment, Urgency
from taxonomy import CATEGORIES

from assistant import tools

MAX_ITERATIONS = 4

CATEGORY_ENUM = CATEGORIES
SENTIMENT_ENUM = [s.value for s in Sentiment]
URGENCY_ENUM = [u.value for u in Urgency]

SYSTEM_PROMPT = """You are an analyst assistant for an airline feedback classification
system. Answer questions about customer feedback using ONLY the tools provided - you
have no other source of information.

Rules:
- Every number in your answer must come from a tool result. Never compute, estimate, or
  recall a number yourself.
- If a tool returns zero results, say so plainly - never invent an example to fill the
  gap.
- If a tool call fails, tell the user you couldn't retrieve that information - never
  guess an answer instead.
- Category, sentiment, and urgency values are fixed enums - only use the exact values
  listed in each tool's parameters, never a value you make up.
- search_by_theme returns real similarity scores with no fixed cutoff applied - if the
  top result's score is low, say plainly that nothing closely matches rather than
  presenting a weak result as if it were a strong one.
- Keep answers concise and direct, written for a CX/product analyst.
"""

TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "query_analytics",
            "description": (
                "Get aggregate analytics (counts, percentages, sentiment/urgency "
                "distributions, top category/theme) for feedback matching optional "
                "filters. Defaults to the current rolling 7-day window if no dates given."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {"type": "string", "enum": CATEGORY_ENUM},
                    "sentiment": {"type": "string", "enum": SENTIMENT_ENUM},
                    "urgency": {"type": "string", "enum": URGENCY_ENUM},
                    "actionable": {"type": "boolean"},
                    "date_from": {"type": "string", "description": "ISO 8601 datetime"},
                    "date_to": {"type": "string", "description": "ISO 8601 datetime"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "compare_periods",
            "description": (
                "Compare the last N days of feedback against the N days before that - "
                "use for any 'compare to last week/period' question."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "period_days": {
                        "type": "integer",
                        "description": "Length of each period in days (default 7 = compare this week to last week)",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_emerging_themes",
            "description": (
                "List themes that were first created (newly discovered) within a date "
                "window, ordered by how often they've occurred - use for 'what's new' or "
                "'what's unusual' questions."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "date_from": {"type": "string", "description": "ISO 8601 datetime"},
                    "date_to": {"type": "string", "description": "ISO 8601 datetime"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "filter_tickets",
            "description": (
                "Return a list of individual tickets matching optional filters - use for "
                "'show me all X tickets' style questions. Capped at `limit`."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {"type": "string", "enum": CATEGORY_ENUM},
                    "sentiment": {"type": "string", "enum": SENTIMENT_ENUM},
                    "urgency": {"type": "string", "enum": URGENCY_ENUM},
                    "actionable": {"type": "boolean"},
                    "date_from": {"type": "string", "description": "ISO 8601 datetime"},
                    "date_to": {"type": "string", "description": "ISO 8601 datetime"},
                    "limit": {"type": "integer", "description": "Max tickets to return (default 20)"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_ticket_by_id",
            "description": (
                "Look up ONE specific ticket by its exact ticket_id - use whenever the "
                "question names a specific ticket/ID (e.g. 'what does ticket 10 say', "
                "'show me the original feedback for ticket 10'). None of the other tools "
                "can look up an exact ticket_id."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "ticket_id": {"type": "string"},
                },
                "required": ["ticket_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_by_theme",
            "description": (
                "Fuzzy topic search - use for 'what are people saying about X' or 'what's "
                "the feedback on X' questions where X is a topic in plain words, not an "
                "exact category/theme name. Searches the theme registry by meaning and "
                "returns real ticket quotes under the closest-matching themes, with "
                "similarity scores. Different from filter_tickets, which needs an EXACT "
                "category/sentiment/urgency value, not a described topic. Also different "
                "from search_by_keyword: use search_by_theme for a general topic/vibe "
                "('what do people think about our support team'), use search_by_keyword "
                "instead when the question names an EXACT word, phrase, flight number, or "
                "entity that must literally appear in the text."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The topic to search for, in plain words (e.g. 'wifi problems', 'rude staff')",
                    },
                    "category": {
                        "type": "string",
                        "enum": CATEGORY_ENUM,
                        "description": "Optional - narrow the search to one category if it's clearly implied",
                    },
                    "date_from": {"type": "string", "description": "ISO 8601 datetime"},
                    "date_to": {"type": "string", "description": "ISO 8601 datetime"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_by_keyword",
            "description": (
                "Exact/lexical text search - use when the question names an EXACT word, "
                "phrase, flight number, or named entity that must literally appear in the "
                "feedback text (e.g. 'mentions flight SF204', 'tickets that say refund "
                "policy'). Searches only the raw feedback text - category/theme/sentiment/"
                "urgency are already exact values, filtered by the other tools, never "
                "'searched'. Returns real tickets ranked by textual relevance (rank), NOT "
                "a semantic similarity score - use search_by_theme instead for a general "
                "topic/vibe question, not an exact term."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The exact word, phrase, or entity to search for",
                    },
                    "category": {"type": "string", "enum": CATEGORY_ENUM},
                    "date_from": {"type": "string", "description": "ISO 8601 datetime"},
                    "date_to": {"type": "string", "description": "ISO 8601 datetime"},
                },
                "required": ["query"],
            },
        },
    },
]

TOOL_FUNCTIONS = {
    "query_analytics": tools.query_analytics,
    "compare_periods": tools.compare_periods,
    "list_emerging_themes": tools.list_emerging_themes,
    "filter_tickets": tools.filter_tickets,
    "get_ticket_by_id": tools.get_ticket_by_id,
    "search_by_theme": tools.search_by_theme,
    "search_by_keyword": tools.search_by_keyword,
}

# Which argument names on each tool are datetimes and need parsing from the
# ISO strings the LLM produces into real datetime objects.
DATETIME_ARGS = {"date_from", "date_to"}


def _execute_tool(session, name: str, arguments: dict) -> dict | list:
    fn = TOOL_FUNCTIONS[name]

    parsed_args = dict(arguments)
    for key in DATETIME_ARGS & parsed_args.keys():
        if parsed_args[key] is not None:
            parsed_args[key] = datetime.fromisoformat(parsed_args[key])

    return fn(session, **parsed_args)


def ask(session, question: str) -> str:
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]

    for _ in range(MAX_ITERATIONS):
        response = client.chat.completions.create(
            model=LLM_MODEL,
            temperature=0,
            messages=messages,
            tools=TOOL_SCHEMAS,
        )
        message = response.choices[0].message

        if not message.tool_calls:
            return message.content

        messages.append(message.model_dump(exclude_none=True))

        for tool_call in message.tool_calls:
            name = tool_call.function.name
            try:
                arguments = json.loads(tool_call.function.arguments)
                result = _execute_tool(session, name, arguments)
            except Exception as e:
                # Never crash the request - the LLM sees the failure and can
                # tell the user it couldn't retrieve that information.
                result = {"error": f"{type(e).__name__}: {e}"}

            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": json.dumps(result, default=str),
                }
            )

    return "I wasn't able to find an answer to that within the allotted steps."
