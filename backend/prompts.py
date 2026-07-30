"""
Classification prompt template - isolated so wording/few-shot examples can be
iterated on independently of the calling/orchestration logic.

Few-shot examples are deliberately chosen, not random - each teaches the model
one specific distinction. See the `why` field on each; that's also the answer
to "why did you pick these examples" during review.

Phase D change: the model now EXTRACTS a theme as free text (a raw phrase),
instead of picking from a fixed per-category list. The fixed lists that used
to live here moved to being the *seed data* for theme_registry (Phase C) -
matching/canonicalizing a raw phrase against that registry is Phase E, not
this prompt's job. This prompt's only job is to produce a clean, consistently
phrased raw theme.
"""

from taxonomy import CATEGORIES

CATEGORY_LIST_TEXT = "\n".join(f'- "{category}"' for category in CATEGORIES)

CATEGORY_BOUNDARY_NOTES = """
Category boundary rules (these categories are the easiest to confuse - follow exactly):
- Baggage vs Refunds & Compensation: if the root problem is the physical bag (lost,
  damaged, delayed), the category is "baggage" even if the customer also demands
  compensation. Use "refunds_compensation" only when the refund/compensation request is
  NOT rooted in a bag problem.
- Payments & Billing vs Refunds & Compensation: "payments_billing" is for something wrong
  with a charge itself (duplicate, failed, unexpected). "refunds_compensation" is for
  cases where the charge was correct but money is owed back (e.g. a promised refund that
  hasn't arrived, or compensation for a service failure).
- Flight Disruption vs Technical/Platform: "flight_disruption" is the actual flight being
  late/cancelled/rerouted. "technical_platform" is the app/website/check-in system being
  broken, independent of whether the flight itself is affected.
- Discrimination Complaint vs Feedback & Complaints: "discrimination_complaint" requires
  an explicit allegation tied to a protected characteristic (race, disability, gender,
  age, religion, etc). Generic rudeness or poor service with no such allegation stays in
  "feedback_complaints".
- Safety Incident vs Flight Disruption: any element of physical harm, medical emergency,
  or security threat routes to "safety_incident" - even if the customer describes it
  calmly. Urgency is based on impact, not on how angry or calm the wording is.
"""

OUT_OF_SCOPE_NOTES = """
Out-of-scope input handling: if the feedback is empty, pure gibberish, spam, or not
related to any real issue/experience, do not force it into a category. Classify it as
category "general_inquiry", theme "Unclear", sentiment "Neutral", sentiment_score 0.0,
urgency "Low", actionable false, additional_issues []. Do not guess a specific category
just to avoid using this fallback.
"""

THEME_EXTRACTION_NOTES = """
Theme extraction rules:
- The theme is a concise 3-6 word NOUN PHRASE naming the specific reason for the
  feedback - e.g. "Damaged Baggage", "Duplicate Charge On Renewal", "Rude Gate Agent".
- No full sentences. No verbs like "is"/"was"/"has been". No pronouns.
- Do not just restate the category name (e.g. do not output "Baggage Issue" for the
  "baggage" category - name the SPECIFIC problem, e.g. "Damaged Baggage").
- Be consistent: the same underlying problem should be phrased the same way across
  different tickets whenever possible (e.g. always "Duplicate Charge", not sometimes
  "Charged Twice" and sometimes "Double Billing" for the same kind of issue).
"""

# Each example: (feedback, expected_output, why_this_example_was_chosen)
FEW_SHOT_EXAMPLES = [
    (
        "Airline lost my checked bag and it's been a week with no update, I've had to "
        "buy new clothes and toiletries with no help from support.",
        {
            "primary_category": "baggage",
            "primary_theme": "Lost Baggage",
            "sentiment": "Negative",
            "sentiment_score": -0.8,
            "urgency": "High",
            "actionable": True,
            "additional_issues": [
                {"category": "refunds_compensation", "theme": "Compensation Request", "urgency": "Medium"}
            ],
        },
        "Teaches the baggage-vs-refunds boundary: root cause (lost bag) wins as primary "
        "even though compensation is also mentioned; also shows elapsed-time-with-no-"
        "resolution pushing urgency to High.",
    ),
    (
        "So happy my flight is again delayed by 4 hrs",
        {
            "primary_category": "flight_disruption",
            "primary_theme": "Flight Delay",
            "sentiment": "Negative",
            "sentiment_score": -0.6,
            "urgency": "Medium",
            "actionable": True,
            "additional_issues": [],
        },
        "Teaches sarcasm detection: cheerful surface wording describing a clearly "
        "negative situation must not be scored as Positive.",
    ),
    (
        "I was charged twice for my ticket and then my seat was changed without any notice.",
        {
            "primary_category": "payments_billing",
            "primary_theme": "Duplicate Charge",
            "sentiment": "Negative",
            "sentiment_score": -0.7,
            "urgency": "High",
            "actionable": True,
            "additional_issues": [
                {"category": "reservations_ticketing", "theme": "Booking Error", "urgency": "Medium"}
            ],
        },
        "Teaches multi-issue detection across two different categories, and that the "
        "financial-harm issue outranks the seat-change issue for primary/urgency.",
    ),
    (
        "The crew was incredibly kind and made my long flight so much easier, thank you!",
        {
            "primary_category": "feedback_complaints",
            "primary_theme": "Positive Experience",
            "sentiment": "Positive",
            "sentiment_score": 0.9,
            "urgency": "Low",
            "actionable": False,
            "additional_issues": [],
        },
        "Teaches that urgency/actionable are independent of sentiment intensity - "
        "strongly positive feedback still requires no follow-up action.",
    ),
    (
        "During turbulence a passenger hit their head on the overhead bin and needed "
        "medical attention after landing.",
        {
            "primary_category": "safety_incident",
            "primary_theme": "Turbulence Injury",
            "sentiment": "Negative",
            "sentiment_score": -0.6,
            "urgency": "High",
            "actionable": True,
            "additional_issues": [],
        },
        "Teaches that urgency is impact-based, not tone-based: this is stated fairly "
        "matter-of-factly but must still be High urgency because of physical harm.",
    ),
    (
        "The gate agent refused to let me board with my service animal and made "
        "dismissive comments about my disability.",
        {
            "primary_category": "discrimination_complaint",
            "primary_theme": "Disability Discrimination",
            "sentiment": "Negative",
            "sentiment_score": -0.9,
            "urgency": "High",
            "actionable": True,
            "additional_issues": [],
        },
        "Teaches the discrimination-vs-generic-complaint boundary: an explicit "
        "protected-characteristic allegation routes here, not to feedback_complaints.",
    ),
]


def _format_few_shot_block() -> str:
    import json

    blocks = []
    for feedback, output, _why in FEW_SHOT_EXAMPLES:
        blocks.append(
            f'Feedback: "{feedback}"\nOutput: {json.dumps(output)}'
        )
    return "\n\n".join(blocks)


FEW_SHOT_TEXT = _format_few_shot_block()

CLASSIFICATION_PROMPT = """You are classifying a single piece of airline customer feedback.

Note: feedback text may be sarcastic (e.g. praising words used to describe a bad
experience) - judge sentiment and urgency from the real situation described, not just
the surface tone of the words.
{boundary_notes}
{out_of_scope_notes}
{theme_notes}
Categories (pick exactly one - never invent a category):
{categories}

Examples:
{examples}

Now classify this feedback. Return ONLY valid JSON, no markdown, no extra text, in this
exact shape:
{{
  "primary_category": "<one of the categories above>",
  "primary_theme": "<a concise 3-6 word noun phrase - see theme extraction rules above>",
  "sentiment": "Positive" | "Neutral" | "Negative",
  "sentiment_score": <float from -1.0 to 1.0, sign-consistent with sentiment>,
  "urgency": "Low" | "Medium" | "High",
  "actionable": true | false,
  "additional_issues": [
    {{"category": "<category>", "theme": "<noun phrase>", "urgency": "Low" | "Medium" | "High"}}
  ]
}}

"additional_issues" should be an empty list if there is only one issue in the feedback.

Feedback: "{feedback}"
"""


def build_classification_prompt(feedback: str) -> str:
    return CLASSIFICATION_PROMPT.format(
        boundary_notes=CATEGORY_BOUNDARY_NOTES,
        out_of_scope_notes=OUT_OF_SCOPE_NOTES,
        theme_notes=THEME_EXTRACTION_NOTES,
        categories=CATEGORY_LIST_TEXT,
        examples=FEW_SHOT_TEXT,
        feedback=feedback,
    )


SUMMARY_PROMPT = """You are writing a short executive summary of a batch of airline
customer feedback, for a customer experience leader.

Use ONLY the numbers given below. Do not invent, estimate, or contradict any figure -
every number you mention must come directly from this data. Your job is to narrate these
pre-computed numbers into readable prose, not to calculate anything yourself.

Data:
{facts}

Write 3-5 sentences in plain English. Call out the biggest recurring issue, the overall
sentiment picture, and anything that needs urgent attention. Make it something a CX
leader could act on immediately - you don't need to restate every number, just the most
important ones.
"""


def build_summary_prompt(facts: dict) -> str:
    import json

    return SUMMARY_PROMPT.format(facts=json.dumps(facts, indent=2))
