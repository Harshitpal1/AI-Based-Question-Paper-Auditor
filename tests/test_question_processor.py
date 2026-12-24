import unittest

from backend.question_processor import extract_questions


class QuestionProcessorTests(unittest.TestCase):
    def test_parses_top_level_subquestions_and_wrapped_lines(self):
        questions = extract_questions(
            "Q1. Define a data structure. [2 marks]\n"
            "Q2: Explain the following\n"
            "with one example.\n"
            "1(a) Compare arrays and lists.\n"
            "1(b) State a use case.\n"
            "(c) Add a brief note."
        )

        self.assertEqual([question["question_number"] for question in questions], ["Q1", "Q2", "1(a)", "1(b)", "1(c)"])
        self.assertEqual(questions[0]["marks"], 2)
        self.assertEqual(questions[1]["text"], "Explain the following with one example.")
        self.assertEqual(questions[-1]["parent_question_number"], "1")

    def test_ignores_unlabelled_preamble(self):
        self.assertEqual(
            [question["text"] for question in extract_questions("Answer all questions.\n1) Explain hashing.")],
            ["Explain hashing."],
        )


if __name__ == "__main__":
    unittest.main()
