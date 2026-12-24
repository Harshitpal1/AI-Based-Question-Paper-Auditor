import unittest

from utils.demo_data import BLOOM_LEVELS, COURSE_OUTCOMES, get_questions, get_repeated_pairs, get_topics


class DemoDataTests(unittest.TestCase):
    def test_questions_have_unique_ids_and_valid_categories(self):
        questions = get_questions()
        self.assertEqual(len(questions), 12)
        self.assertTrue(questions["Question ID"].is_unique)
        self.assertTrue(set(questions["Bloom level"]).issubset(BLOOM_LEVELS))
        self.assertTrue(set(questions["Course outcome"]).issubset(COURSE_OUTCOMES))
        self.assertTrue(set(questions["Difficulty"]).issubset({"Easy", "Medium", "Difficult"}))

    def test_topic_and_similarity_samples_are_well_formed(self):
        topics = get_topics()
        self.assertEqual(len(topics), 9)
        self.assertEqual(int(topics["Status"].eq("Covered").sum()), 7)
        pairs = get_repeated_pairs()
        self.assertTrue(pairs["Similarity"].between(0, 100).all())
        self.assertIn("Exact match", set(pairs["Match type"]))


if __name__ == "__main__":
    unittest.main()
