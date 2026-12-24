import pandas as pd
import streamlit as st


BLOOM_LEVELS = ["Remember", "Understand", "Apply", "Analyze", "Evaluate", "Create"]
COURSE_OUTCOMES = ["CO-1", "CO-2", "CO-3", "CO-4"]

_QUESTION_ROWS = [
    ("Q-01", "Define an abstract data type and give one example.", 2, "Data types", "Remember", "CO-1", "Easy", 1),
    ("Q-02", "Explain how a stack supports function calls.", 4, "Stacks", "Understand", "CO-1", "Easy", 1),
    ("Q-03", "Convert the expression to postfix notation using a stack.", 5, "Stacks", "Apply", "CO-2", "Medium", 2),
    ("Q-04", "Trace the queue after the following enqueue and dequeue operations.", 4, "Queues", "Apply", "CO-2", "Medium", 2),
    ("Q-05", "Compare the time complexity of insertion in an array and linked list.", 5, "Linked lists", "Analyze", "CO-2", "Medium", 2),
    ("Q-06", "Construct a binary search tree from the given sequence.", 6, "Trees", "Apply", "CO-3", "Medium", 2),
    ("Q-07", "Analyze the best and worst case of quicksort.", 6, "Sorting", "Analyze", "CO-3", "Difficult", 3),
    ("Q-08", "Select a suitable sorting method for a nearly sorted data set and justify.", 6, "Sorting", "Evaluate", "CO-3", "Difficult", 3),
    ("Q-09", "Illustrate breadth-first traversal for the given graph.", 5, "Graphs", "Apply", "CO-4", "Medium", 2),
    ("Q-10", "Evaluate the impact of a collision resolution strategy in hashing.", 6, "Hashing", "Evaluate", "CO-4", "Difficult", 3),
    ("Q-11", "Describe the purpose of a hash function.", 2, "Hashing", "Understand", "CO-1", "Easy", 1),
    ("Q-12", "Design a data structure for efficient priority-based scheduling.", 8, "Heaps", "Create", "CO-4", "Difficult", 3),
]


def get_questions() -> pd.DataFrame:
    return pd.DataFrame(
        _QUESTION_ROWS,
        columns=[
            "Question ID",
            "Question",
            "Marks",
            "Topic",
            "Bloom level",
            "Course outcome",
            "Difficulty",
            "Difficulty score",
        ],
    )


def get_topics() -> pd.DataFrame:
    questions = get_questions()
    topic_names = [
        "Stacks",
        "Queues",
        "Linked lists",
        "Trees",
        "Sorting",
        "Graphs",
        "Hashing",
        "Greedy algorithms",
        "Dynamic programming",
    ]
    counts = questions["Topic"].value_counts()
    return pd.DataFrame(
        {
            "Topic": topic_names,
            "Questions": [int(counts.get(topic, 0)) for topic in topic_names],
        }
    ).assign(Status=lambda frame: frame["Questions"].map(lambda count: "Covered" if count else "Uncovered"))


def get_repeated_pairs() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "Paper A": "End-Semester · 2024",
                "Question A": "Explain how a stack supports function calls.",
                "Paper B": "Mid-Semester · 2025",
                "Question B": "Explain how a stack supports function calls.",
                "Similarity": 100,
                "Match type": "Exact match",
            },
            {
                "Paper A": "End-Semester · 2024",
                "Question A": "Compare the time complexity of insertion in an array and linked list.",
                "Paper B": "End-Semester · 2025",
                "Question B": "Compare insertion time complexity for arrays and linked lists.",
                "Similarity": 86,
                "Match type": "Semantic match",
            },
            {
                "Paper A": "Mid-Semester · 2024",
                "Question A": "Describe the purpose of a hash function.",
                "Paper B": "End-Semester · 2025",
                "Question B": "What is the role of a hash function?",
                "Similarity": 79,
                "Match type": "Semantic match",
            },
        ]
    )


def initialize_session() -> None:
    if "uploaded_documents" not in st.session_state:
        st.session_state.uploaded_documents = []
    if "audit_history" not in st.session_state:
        st.session_state.audit_history = pd.DataFrame(
            [
                ["End-Semester Assessment · 2025", "Data Structures and Algorithms", 12, "78%", "Complete", "18 Nov 2025"],
                ["Mid-Semester Assessment · 2025", "Database Management Systems", 10, "84%", "Complete", "04 Nov 2025"],
                ["Quiz 2 · 2025", "Operating Systems", 8, "66%", "In review", "29 Oct 2025"],
                ["End-Semester Assessment · 2024", "Computer Networks", 14, "91%", "Complete", "12 Oct 2025"],
            ],
            columns=["Paper", "Course", "Questions", "Coverage", "Status", "Date"],
        )
