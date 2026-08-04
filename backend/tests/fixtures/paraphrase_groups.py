"""
Shared test data: groups of hand-written paraphrases of the same underlying
complaint, plus one clearly unrelated complaint per group. Used by both
generate_embeddings_cache.py (which embeds every sentence here exactly once,
via the real API) and tests/semantic/test_theme_matching_quality.py (which
only ever reads the resulting cache, never calls the API itself).

Kept in one place so the two files can never drift out of sync with each
other - if you add a new sentence here, the cache is stale until you re-run
generate_embeddings_cache.py.
"""

PARAPHRASE_GROUPS = [
    {
        "category": "technical_platform",
        "same": [
            "The app crashes every time I try to check in online.",
            "Mobile app keeps freezing whenever I attempt to check in.",
            "Check-in on the app is completely broken on my phone, it just crashes.",
            "Every time I open the app to check in for my flight it force closes.",
        ],
        "different": "I lost my baggage after arrival and nobody can tell me where it is.",
    },
    {
        "category": "baggage",
        "same": [
            "My suitcase never arrived at the destination airport.",
            "My checked bag did not show up on the carousel after landing.",
            "Lost my luggage during the connecting flight, still missing.",
            "The airline misplaced my checked baggage and I haven't gotten it back.",
        ],
        "different": "The in-flight wifi was too slow to load anything useful.",
    },
    {
        "category": "customer_service",
        "same": [
            "Support agent was rude and unhelpful on the phone.",
            "The call center representative had a very bad attitude with me.",
            "Customer service was dismissive and refused to help resolve my issue.",
            "The agent I spoke to on the helpline was impolite and did not listen to my problem.",
        ],
        "different": "My flight was delayed by six hours with no explanation.",
    },
    {
        "category": "refunds",
        "same": [
            "I still haven't received my refund for the cancelled flight.",
            "It's been weeks and my refund request has not been processed.",
            "I was promised a refund after cancellation but no money has come back.",
            "My cancelled ticket refund is still pending with no update from the airline.",
        ],
        "different": "The seat I was assigned did not recline properly during the flight.",
    },
    {
        "category": "flight_delays",
        "same": [
            "My flight was delayed by several hours with no announcement.",
            "We sat on the tarmac for hours before the flight finally departed late.",
            "The departure was pushed back repeatedly with almost no communication.",
            "Boarding was delayed for hours and the airline gave no clear reason why.",
        ],
        "different": "The food served on board was cold and tasted stale.",
    },
]
