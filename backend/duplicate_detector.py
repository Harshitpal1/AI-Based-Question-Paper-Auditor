from __future__ import annotations

from collections import defaultdict
from itertools import combinations

from backend.semantic import exact_normalize, similarity_matrix


def detect_repeated_questions(
    questions: list[dict],
    *,
    threshold: float = 0.78,
) -> tuple[list[dict], str]:
    """Return exact duplicate groups and semantic candidate groups separately."""
    if not 0 <= threshold <= 1:
        raise ValueError("Similarity threshold must be between 0 and 1.")
    exact_buckets: dict[str, list[dict]] = defaultdict(list)
    for question in questions:
        normalized = exact_normalize(str(question.get("question_text") or ""))
        if normalized:
            exact_buckets[normalized].append(question)

    groups = []
    exact_question_ids: set[int] = set()
    for members in exact_buckets.values():
        if len(members) > 1:
            exact_question_ids.update(int(member["id"]) for member in members)
            groups.append(
                {
                    "match_type": "Exact duplicate",
                    "members": [
                        {**member, "question_id": int(member["id"]), "similarity": 1.0}
                        for member in members
                    ],
                    "review_required": True,
                }
            )

    remaining = [question for question in questions if int(question["id"]) not in exact_question_ids]
    if len(remaining) < 2:
        return groups, "exact text normalization"

    matrix, model_name = similarity_matrix(
        [str(question.get("question_text") or "") for question in remaining]
    )
    adjacency: dict[int, set[int]] = defaultdict(set)
    scored_pairs: dict[tuple[int, int], float] = {}
    for left_index, right_index in combinations(range(len(remaining)), 2):
        left, right = remaining[left_index], remaining[right_index]
        score = max(0.0, min(1.0, matrix[left_index][right_index]))
        if score >= threshold:
            left_id, right_id = int(left["id"]), int(right["id"])
            adjacency[left_id].add(right_id)
            adjacency[right_id].add(left_id)
            scored_pairs[(left_id, right_id)] = score

    by_id = {int(question["id"]): question for question in remaining}
    visited: set[int] = set()
    for root in adjacency:
        if root in visited:
            continue
        component: set[int] = set()
        stack = [root]
        while stack:
            current = stack.pop()
            if current in component:
                continue
            component.add(current)
            stack.extend(adjacency[current] - component)
        visited.update(component)
        if len(component) < 2:
            continue
        component_pairs = [
            score
            for (left_id, right_id), score in scored_pairs.items()
            if left_id in component and right_id in component
        ]
        mean_score = sum(component_pairs) / len(component_pairs) if component_pairs else 0.0
        groups.append(
            {
                "match_type": "Semantic candidate",
                "members": [
                    {
                        **by_id[question_id],
                        "question_id": question_id,
                        "similarity": round(mean_score, 3),
                    }
                    for question_id in sorted(component, key=lambda value: by_id[value].get("position", value))
                ],
                "review_required": True,
                "mean_similarity": round(mean_score, 3),
            }
        )
    return groups, model_name
