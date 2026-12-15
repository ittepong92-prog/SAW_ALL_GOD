import unittest

from saw_all_god.paths import validate_repo_path


class ValidateRepoPathTests(unittest.TestCase):
    def test_accepts_nested_relative_path(self):
        self.assertEqual(validate_repo_path("src/module/file.py"), "src/module/file.py")

    def test_rejects_absolute_path(self):
        with self.assertRaises(ValueError):
            validate_repo_path("/etc/passwd")

    def test_rejects_parent_segments(self):
        for path in ("../secret", "src/../../secret", "src/../secret"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                validate_repo_path(path)

    def test_rejects_windows_paths_and_nul(self):
        for path in ("src\\file.py", "src/\x00file.py"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                validate_repo_path(path)


if __name__ == "__main__":
    unittest.main()
