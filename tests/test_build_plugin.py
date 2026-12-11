import os
import tempfile
import unittest
import zipfile

from scripts.build_plugin import (
    INCLUDE_FILES,
    build_plugin,
    read_plugin_version,
    validate_tag_version,
)


class TestBuildPlugin(unittest.TestCase):
    def test_plugin_zip_contents_and_syntax(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_zip = os.path.join(tmp, 'AudiobookForge.zip')
            built = build_plugin(out_zip=out_zip)
            self.assertTrue(os.path.isfile(built))
            with zipfile.ZipFile(built, 'r') as zf:
                names = set(zf.namelist())
                expected = {p.replace('\\', '/') for p in INCLUDE_FILES}
                self.assertEqual(names, expected)
                self.assertIn('plugin-import-name-audiobook_forge.txt', names)
                for name in names:
                    if name.endswith('.py'):
                        src = zf.read(name).decode('utf-8')
                        compile(src, name, 'exec')

    def test_version_parsing_and_tag_validation(self):
        self.assertEqual(read_plugin_version(), (1, 0, 0))
        self.assertEqual(validate_tag_version('v1.0.0'), (1, 0, 0))
        self.assertEqual(validate_tag_version('1.0.0'), (1, 0, 0))
        self.assertEqual(validate_tag_version('v1.0.0-rc.1'), (1, 0, 0))
        with self.assertRaises(ValueError):
            validate_tag_version('v2.0.0')
        with self.assertRaises(ValueError):
            validate_tag_version('not-a-version')


if __name__ == '__main__':
    unittest.main()
