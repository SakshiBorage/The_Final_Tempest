"""
Category + theme taxonomy - single source of truth.

Categories are carried over from the earlier ticket-routing task.
Themes are designed fresh for this task (each category owns its own theme list).
"""

THEMES_BY_CATEGORY = {
    "flight_disruption": [
        "Flight Delay", "Flight Cancellation", "Missed Connection",
        "Schedule Change", "No Communication/Updates",
    ],
    "baggage": [
        "Lost Baggage", "Delayed Baggage", "Damaged Baggage", "Baggage Fee Dispute",
    ],
    "reservations_ticketing": [
        "Booking Error", "Seat Selection Issue", "Passenger Detail Correction",
        "Ticket Change Fee",
    ],
    "refunds_compensation": [
        "Refund Delay", "Refund Denied", "Compensation Request", "Voucher/Credit Issue",
    ],
    "payments_billing": [
        "Duplicate Charge", "Payment Failure", "Unexpected Charge", "Invoice Error",
    ],
    "loyalty_program": [
        "Points Not Credited", "Tier Status Issue", "Redemption Problem",
        "Membership Benefit Dispute",
    ],
    "account_access": [
        "Login Failure", "Password Reset", "Account Locked", "Profile Update Issue",
    ],
    "special_assistance": [
        "Wheelchair Service Failure", "Medical Accommodation Issue",
        "Unaccompanied Minor Issue", "Service Animal Issue",
    ],
    "discrimination_complaint": [
        "Racial/Ethnic Discrimination", "Disability Discrimination",
        "Gender-Based Discrimination", "Age Discrimination",
    ],
    "fraud_security": [
        "Unauthorized Transaction", "Account Takeover", "Phishing Attempt",
        "Data Breach Concern",
    ],
    "safety_incident": [
        "In-Flight Medical Emergency", "Turbulence Injury", "Security Threat Report",
        "Equipment Malfunction",
    ],
    "technical_platform": [
        "Website/App Crash", "Check-in Failure", "Booking Site Error", "Mobile App Bug",
    ],
    "feedback_complaints": [
        "Staff Behavior Complaint", "Service Quality Complaint", "Positive Experience",
        "General Complaint",
    ],
    "general_inquiry": [
        "Policy Question", "Flight Status Inquiry", "General Information Request", "Unclear",
    ],
}

CATEGORIES = list(THEMES_BY_CATEGORY.keys())

# Used as the classification's escape hatch when everything else fails.
FALLBACK_CATEGORY = "general_inquiry"
FALLBACK_THEME = "Unclear"
