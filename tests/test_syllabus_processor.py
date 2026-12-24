import unittest

from backend.syllabus_processor import extract_syllabus


class SyllabusProcessorTests(unittest.TestCase):
    def test_extracts_subject_units_topics_and_nested_subtopics(self):
        syllabus = extract_syllabus(
            "Subject: Data Structures\n"
            "UNIT I: Linear Structures\n"
            "- Arrays\n"
            "  - Traversal\n"
            "  - Insertion\n"
            "- Linked lists\n"
            "UNIT II - Trees\n"
            "• Binary search trees",
            "sample.pdf",
        )

        self.assertEqual(syllabus["subject_name"], "Data Structures")
        self.assertEqual([unit["unit_number"] for unit in syllabus["units"]], ["I", "II"])
        self.assertEqual(syllabus["units"][0]["unit_title"], "Linear Structures")
        self.assertEqual(syllabus["units"][0]["topics"][0]["name"], "Arrays")
        self.assertEqual(
            [item["name"] for item in syllabus["units"][0]["topics"][0]["subtopics"]],
            ["Traversal", "Insertion"],
        )

    def test_uses_first_non_generic_title_as_subject_fallback(self):
        syllabus = extract_syllabus("Computer Networks\nUNIT 1: Fundamentals\n- Layering", "other-name.pdf")
        self.assertEqual(syllabus["subject_name"], "Computer Networks")

    def test_extracts_only_explicit_course_outcomes(self):
        syllabus = extract_syllabus(
            "Subject: Data Structures\n"
            "CO1: Analyze data structures and their complexity.\n"
            "Course Outcome CO2 - Implement suitable tree operations.\n"
            "UNIT I: Trees\n- Traversal",
            "sample.pdf",
        )
        self.assertEqual(
            syllabus["course_outcomes"],
            [
                {"code": "CO1", "description": "Analyze data structures and their complexity"},
                {"code": "CO2", "description": "Implement suitable tree operations"},
            ],
        )


if __name__ == "__main__":
    unittest.main()
