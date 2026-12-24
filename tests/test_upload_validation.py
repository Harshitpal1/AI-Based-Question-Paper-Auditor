import unittest

from pages.upload import MAX_FILE_BYTES, _validate_files


class FakeUpload:
    def __init__(self, name: str, content: bytes):
        self.name = name
        self._content = content
        self.size = len(content)

    def getvalue(self) -> bytes:
        return self._content


class UploadValidationTests(unittest.TestCase):
    def test_accepts_pdf_signature_and_rejects_invalid_files(self):
        accepted, errors = _validate_files(
            [
                FakeUpload("valid.pdf", b"%PDF-1.7 sample"),
                FakeUpload("renamed.pdf", b"not a PDF"),
                FakeUpload("notes.txt", b"%PDF-1.7 sample"),
                FakeUpload("large.pdf", b"%PDF-" + b"x" * MAX_FILE_BYTES),
            ],
            "Question paper",
        )

        self.assertEqual([document["Document"] for document in accepted], ["valid.pdf"])
        self.assertEqual(len(errors), 3)


if __name__ == "__main__":
    unittest.main()
