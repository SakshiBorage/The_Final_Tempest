"""
Streamlit UI - a plain HTTP client to the FastAPI backend.

No classification logic here: every number/label on screen comes straight
from the backend's response (classify() output + analytics.py's aggregates).
This file only renders what it's given.
"""

import os

import requests
import streamlit as st

BACKEND_URL = os.environ.get("BACKEND_URL", "http://localhost:8000")

st.set_page_config(page_title="Feedback Classification", layout="wide")
st.title("Airline Feedback Classification")

single_tab, batch_tab = st.tabs(["Single Feedback", "Batch CSV Upload"])

with single_tab:
    feedback_text = st.text_area("Feedback text", height=120)

    if st.button("Classify", key="classify_single"):
        if not feedback_text.strip():
            st.warning("Enter some feedback text first.")
        else:
            with st.spinner("Classifying..."):
                response = requests.post(
                    f"{BACKEND_URL}/classify",
                    json={"feedback": feedback_text},
                    timeout=30,
                )

            if response.status_code != 200:
                st.error(f"Request failed ({response.status_code}): {response.text}")
            else:
                result = response.json()
                col1, col2, col3 = st.columns(3)
                col1.metric("Category", result["primary_category"])
                col2.metric("Theme", result["primary_theme"])
                col3.metric("Sentiment", result["sentiment"], f"{result['sentiment_score']:.2f}")

                col4, col5 = st.columns(2)
                col4.metric("Urgency", result["urgency"])
                col5.metric("Actionable", "Yes" if result["actionable"] else "No")

                if result["additional_issues"]:
                    st.write("**Additional issues:**")
                    st.json(result["additional_issues"])

with batch_tab:
    uploaded_file = st.file_uploader("Upload a feedback CSV", type=["csv"])

    if uploaded_file is not None and st.button("Process CSV", key="classify_batch"):
        with st.spinner("Processing CSV..."):
            response = requests.post(
                f"{BACKEND_URL}/classify/csv",
                files={"file": (uploaded_file.name, uploaded_file.getvalue(), "text/csv")},
                timeout=300,
            )

        if response.status_code != 200:
            st.error(f"Request failed ({response.status_code}): {response.text}")
        else:
            data = response.json()
            analytics = data["analytics"]

            st.subheader("Executive Summary")
            st.info(data["executive_summary"])

            st.subheader("Overview")
            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Total Feedback", data["total_rows"])
            k2.metric("Processed", data["processed"])
            k3.metric("Skipped Rows", data["skipped"])
            k4.metric("Processing Success Rate", f"{data['processing_success_rate']:.1f}%")

            k5, k6, k7, k8 = st.columns(4)
            k5.metric("Positive %", f"{analytics['positive_pct']:.1f}%")
            k6.metric("Negative %", f"{analytics['negative_pct']:.1f}%")
            k7.metric("Avg Sentiment Score", f"{analytics['avg_sentiment_score']:.2f}")
            k8.metric("High Urgency", analytics["high_urgency_count"])

            k9, k10, k11, k12 = st.columns(4)
            k9.metric("Actionable", analytics["actionable_count"])
            k10.metric("Top Category", analytics["top_category"] or "-")
            k11.metric("Top Theme (overall)", analytics["top_theme"] or "-")
            k12.metric("Top Theme (within Top Category)", analytics["top_theme_in_top_category"] or "-")

            if data["skip_reasons"]:
                with st.expander(f"Why {data['skipped']} row(s) were skipped"):
                    st.json(data["skip_reasons"])

            st.subheader("Distributions")
            c1, c2 = st.columns(2)
            with c1:
                st.write("Category")
                st.bar_chart(analytics["category_distribution"])
                st.write("Urgency (primary issue only)")
                st.bar_chart(analytics["urgency_distribution"])
            with c2:
                st.write("Sentiment")
                st.bar_chart(analytics["sentiment_distribution"])
                st.write("Theme")
                st.bar_chart(analytics["theme_distribution"])

            with st.expander("Urgency including secondary issues (roll-up)"):
                st.caption(
                    "Includes urgency from additional_issues, not just each ticket's "
                    "primary issue - a ticket with a mild primary issue but an urgent "
                    "secondary issue shows up here even if it doesn't in the chart above."
                )
                st.bar_chart(analytics["urgency_rollup_distribution"])

            st.subheader("Feedback Explorer")
            category_filter = st.multiselect(
                "Filter by category",
                options=sorted(analytics["category_distribution"].keys()),
            )
            rows = data["results"]
            if category_filter:
                rows = [r for r in rows if r["primary_category"] in category_filter]
            st.dataframe(rows, use_container_width=True)
