import os
import tempfile
import unittest

from plugin.device_transfer import copy_files_to_directory, detect_kobo_devices


class TestDeviceTransfer(unittest.TestCase):
    def test_detect_kobo_and_copy_to_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            kobo_root = os.path.join(tmp, 'KOBOeReader')
            other_root = os.path.join(tmp, 'USBDrive')
            os.makedirs(os.path.join(kobo_root, '.kobo'))
            os.makedirs(other_root)
            with open(os.path.join(kobo_root, '.kobo', 'version'), 'w', encoding='utf-8') as fh:
                fh.write('N418,4.19.14123,4.38.21908,4.19.14123,4.19.14123,00000000')

            detected = detect_kobo_devices(search_roots=[kobo_root, other_root])
            self.assertEqual(len(detected), 1)
            self.assertEqual(detected[0].device_type, 'kobo')
            self.assertEqual(detected[0].target_dir, os.path.abspath(kobo_root))
            self.assertIn('4.38.21908', detected[0].name)

            src_file = os.path.join(tmp, 'Story.mp3z')
            with open(src_file, 'wb') as fh:
                fh.write(b'PKTEST')
            copied = copy_files_to_directory([src_file], detected[0].target_dir)
            self.assertEqual(len(copied), 1)
            self.assertTrue(os.path.isfile(os.path.join(kobo_root, 'Story.mp3z')))


if __name__ == '__main__':
    unittest.main()
