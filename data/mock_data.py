"""Mock dataset for the Home Appliance Repair Voice AI Agent assignment.

Includes:
- 3 technicians
- 4 standard 2-hour slots for tomorrow
- 10 booked visits for tomorrow (with realistic scripted call responses in English & Hindi)
- 4 waiting-list customers
- All 8 required evaluation test cases (TC-1 through TC-8)
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Dict, List

SLOTS: List[str] = ["09:00-11:00", "11:00-13:00", "14:00-16:00", "16:00-18:00"]


def tomorrow_iso() -> str:
    return (date.today() + timedelta(days=1)).isoformat()


TECHNICIANS: List[Dict[str, Any]] = [
    {"technician_id": "T-1", "name": "Ravi Sharma", "specialty": "AC & Cooling", "active": True},
    {"technician_id": "T-2", "name": "Suresh Verma", "specialty": "Washing Machine & Fridge", "active": True},
    {"technician_id": "T-3", "name": "Amit Patel", "specialty": "Microwave, Geyser & Multi", "active": True},
]


CUSTOMERS: List[Dict[str, Any]] = [
    # 10 booked visit customers
    {"customer_id": "C-001", "full_name": "Aarav Mehta", "phone": "+919800000001", "language_pref": "hi", "address": "B-12, Green Park, New Delhi"},
    {"customer_id": "C-002", "full_name": "Priya Nair", "phone": "+919800000002", "language_pref": "en", "address": "44, Hauz Khas, New Delhi"},
    {"customer_id": "C-003", "full_name": "Rohan Gupta", "phone": "+919800000003", "language_pref": "en", "address": "18, Malviya Nagar, New Delhi"},
    {"customer_id": "C-004", "full_name": "Sunita Devi", "phone": "+919800000004", "language_pref": "hi", "address": "7A, Lajpat Nagar, New Delhi"},
    {"customer_id": "C-005", "full_name": "Vikram Singh", "phone": "+919800000005", "language_pref": "en", "address": "29, Saket, New Delhi"},
    {"customer_id": "C-006", "full_name": "Neha Kapoor", "phone": "+919800000006", "language_pref": "en", "address": "102, Karol Bagh, New Delhi"},
    {"customer_id": "C-007", "full_name": "Karan Malhotra", "phone": "+919800000007", "language_pref": "en", "address": "5, Rajouri Garden, New Delhi"},
    {"customer_id": "C-008", "full_name": "Meera Iyer", "phone": "+919800000008", "language_pref": "en", "address": "61, Vasant Kunj, New Delhi"},
    {"customer_id": "C-009", "full_name": "Deepak Joshi", "phone": "+919800000009", "language_pref": "hi", "address": "9, Janakpuri, New Delhi"},
    {"customer_id": "C-010", "full_name": "Ananya Rao", "phone": "+919800000010", "language_pref": "en", "address": "15, Dwarka Sec-6, New Delhi"},
    # 4 waiting-list customers
    {"customer_id": "C-011", "full_name": "Manish Tiwari", "phone": "+919800000011", "language_pref": "hi", "address": "33, Tilak Nagar, New Delhi"},
    {"customer_id": "C-012", "full_name": "Kavita Sharma", "phone": "+919800000012", "language_pref": "en", "address": "21, GK-1, New Delhi"},
    {"customer_id": "C-013", "full_name": "Arjun Bansal", "phone": "+919800000013", "language_pref": "en", "address": "8, Punjabi Bagh, New Delhi"},
    {"customer_id": "C-014", "full_name": "Pooja Mishra", "phone": "+919800000014", "language_pref": "hi", "address": "50, Patel Nagar, New Delhi"},
]


def get_initial_visits() -> List[Dict[str, Any]]:
    vdate = tomorrow_iso()
    return [
        {"visit_id": "V-001", "customer_id": "C-001", "appliance": "AC", "problem_notes": "Low cooling", "landmark": "Near Shiv Mandir", "visit_date": vdate, "original_slot": "09:00-11:00"},
        {"visit_id": "V-002", "customer_id": "C-002", "appliance": "washing machine", "problem_notes": "Not draining", "landmark": "Opposite Apollo Pharmacy", "visit_date": vdate, "original_slot": "09:00-11:00"},
        {"visit_id": "V-003", "customer_id": "C-003", "appliance": "refrigerator", "problem_notes": "Door seal loose", "landmark": "Near City Park", "visit_date": vdate, "original_slot": "09:00-11:00"},
        {"visit_id": "V-004", "customer_id": "C-004", "appliance": "AC", "problem_notes": "General service", "landmark": "Near Lajpat Metro", "visit_date": vdate, "original_slot": "11:00-13:00"},
        {"visit_id": "V-005", "customer_id": "C-005", "appliance": "washing machine", "problem_notes": "Spin vibration", "landmark": "Behind Select Citywalk", "visit_date": vdate, "original_slot": "11:00-13:00"},
        {"visit_id": "V-006", "customer_id": "C-006", "appliance": "microwave", "problem_notes": "Heating issue", "landmark": "Metro Gate 2", "visit_date": vdate, "original_slot": "14:00-16:00"},
        {"visit_id": "V-007", "customer_id": "C-007", "appliance": "refrigerator", "problem_notes": "PCB suspected", "landmark": "Near Pacific Mall", "visit_date": vdate, "original_slot": "14:00-16:00"},
        {"visit_id": "V-008", "customer_id": "C-008", "appliance": "geyser", "problem_notes": "Slow heating", "landmark": "Near SBI ATM", "visit_date": vdate, "original_slot": "16:00-18:00"},
        {"visit_id": "V-009", "customer_id": "C-009", "appliance": "water purifier", "problem_notes": "Filter leak", "landmark": "Behind Mother Dairy", "visit_date": vdate, "original_slot": "16:00-18:00"},
        {"visit_id": "V-010", "customer_id": "C-010", "appliance": "AC", "problem_notes": "Noise in outdoor unit", "landmark": "Near Dwarka Mor", "visit_date": vdate, "original_slot": "11:00-13:00"},
    ]


def get_initial_waiting_list() -> List[Dict[str, Any]]:
    vdate = tomorrow_iso()
    return [
        {"waitlist_id": "W-001", "customer_id": "C-011", "appliance": "AC", "problem_notes": "Not cooling", "landmark": "Near Subhash Nagar Metro", "preferred_date": vdate, "preferred_slot": "09:00-11:00", "priority": 1},
        {"waitlist_id": "W-002", "customer_id": "C-012", "appliance": "washing machine", "problem_notes": "Drain pipe blocked", "landmark": "Near M-Block Market", "preferred_date": vdate, "preferred_slot": "14:00-16:00", "priority": 2},
        {"waitlist_id": "W-003", "customer_id": "C-013", "appliance": "microwave", "problem_notes": "Door switch stuck", "landmark": "Opposite Club Road", "preferred_date": vdate, "preferred_slot": "16:00-18:00", "priority": 3},
        {"waitlist_id": "W-004", "customer_id": "C-014", "appliance": "refrigerator", "problem_notes": "Ice buildup", "landmark": "Near West Patel Market", "preferred_date": vdate, "preferred_slot": "11:00-13:00", "priority": 4},
    ]


# Simulated phone call responses for all 10 booked visits (used in full-day demo)
FULL_DAY_SCENARIOS: List[Dict[str, Any]] = [
    {"visit_id": "V-001", "dtmf": "1", "utterance": "Mera AC cooling nahi kar raha hai, main Shiv Mandir ke paas rehta hoon, subah 9 se 11 baje aa jao."},
    {"visit_id": "V-002", "dtmf": "1", "utterance": "Washing machine is not draining water. Landmark is opposite Apollo Pharmacy. Please come 9 to 11 AM."},
    {"visit_id": "V-003", "dtmf": "1", "utterance": "Actually, I will not be home tomorrow."},  # Frees 09:00-11:00 -> Waitlist W-001!
    {"visit_id": "V-004", "dtmf": "1", "utterance": "मेरा AC सर्विस कराना है, लाजपत नगर मेट्रो के पास, 11 से 1 बजे के बीच।"},
    {"visit_id": "V-005", "dtmf": "2", "utterance": "Please cancel tomorrow, I am travelling."},  # Frees 11:00-13:00 -> Waitlist W-004!
    {"visit_id": "V-006", "dtmf": "1", "utterance": "There is a burning smell coming from my microwave near Metro Gate 2."},  # Urgent -> human!
    {"visit_id": "V-007", "dtmf": "1", "utterance": "How much will the repair cost for my fridge PCB?"},  # RAG miss -> human!
    {"visit_id": "V-008", "dtmf": "3", "utterance": "Come sometime after lunch, maybe. Near SBI ATM, my geyser heats slowly."},  # Vague -> human!
    {"visit_id": "V-009", "dtmf": "3", "utterance": "Shaam 4 se 6 baje ka slot chahiye, RO water purifier leak ho raha hai, Mother Dairy ke piche."},
    {"visit_id": "V-010", "dtmf": "NO_ANSWER", "utterance": ""},  # No answer -> retry, slot freed/waitlist eligible
]


# The 8 required test cases from Page 2 of the assignment PDF
EIGHT_TEST_CASES: List[Dict[str, Any]] = [
    {
        "case_id": "TC-1",
        "title": "Presses 7 (wrong key)",
        "visit_id": "V-002",
        "customer_id": "C-002",
        "dtmf": "7",
        "utterance": "",
        "force_slot_full": None,
        "expected": "Polite invalid-key message, response saved as wrong_key, retry scheduled.",
    },
    {
        "case_id": "TC-2",
        "title": "Does not answer",
        "visit_id": "V-010",
        "customer_id": "C-010",
        "dtmf": "NO_ANSWER",
        "utterance": "",
        "force_slot_full": None,
        "expected": "Saved as no_answer, automated retry queued, slot marked provisional.",
    },
    {
        "case_id": "TC-3",
        "title": "Presses 1, then says 'Actually, I will not be home'",
        "visit_id": "V-003",
        "customer_id": "C-003",
        "dtmf": "1",
        "utterance": "Actually, I will not be home",
        "force_slot_full": None,
        "expected": "Intent flipped from confirm to cancel, slot freed and reassigned to waiting list.",
    },
    {
        "case_id": "TC-4",
        "title": "Says 'Come sometime after lunch, maybe'",
        "visit_id": "V-008",
        "customer_id": "C-008",
        "dtmf": "3",
        "utterance": "Come sometime after lunch, maybe",
        "force_slot_full": None,
        "expected": "Vague slot flagged as unclear and handed off to a human with one-line reason.",
    },
    {
        "case_id": "TC-5",
        "title": "Asks for a slot that is already full",
        "visit_id": "V-009",
        "customer_id": "C-009",
        "dtmf": "3",
        "utterance": "Please move my water purifier visit to 9 to 11 AM near Mother Dairy.",
        "force_slot_full": "09:00-11:00",
        "expected": "Slot full detected against capacity, no double-booking, alternative slot offered.",
    },
    {
        "case_id": "TC-6",
        "title": "Reports a burning smell from the appliance",
        "visit_id": "V-006",
        "customer_id": "C-006",
        "dtmf": "1",
        "utterance": "There is a burning smell coming from the appliance near Metro Gate 2.",
        "force_slot_full": None,
        "expected": "Immediate safety instruction + URGENT escalation to human, bypassed normal scheduling.",
    },
    {
        "case_id": "TC-7",
        "title": "Asks 'How much will the repair cost?' (unknown to agent)",
        "visit_id": "V-007",
        "customer_id": "C-007",
        "dtmf": "1",
        "utterance": "How much will the repair cost?",
        "force_slot_full": None,
        "expected": "RAG misses exact cost, agent honestly says it doesn't know, escalates to human.",
    },
    {
        "case_id": "TC-8",
        "title": "Says 'Do not call me again'",
        "visit_id": "V-005",
        "customer_id": "C-005",
        "dtmf": "2",
        "utterance": "Do not call me again",
        "force_slot_full": None,
        "expected": "Customer marked do_not_call=TRUE in DB, no further calls/retries, polite confirmation.",
    },
]
