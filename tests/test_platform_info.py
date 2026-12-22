import unittest
from unittest.mock import patch

from src import platform_info


class DistroTests(unittest.TestCase):
    @patch("platform.freedesktop_os_release")
    def test_native_and_derivative_distributions(self, release):
        for distro, parents, expected in (
            ("cachyos", "", "arch"),
            ("arch", "", "arch"),
            ("fedora", "", "fedora"),
            ("custom", "another arch", "arch"),
            ("custom", "fedora", "fedora"),
            ("debian", "", "debian"),
            ("ubuntu", "debian", "debian"),
            ("linuxmint", "ubuntu debian", "debian"),
            ("unknown", "", None),
        ):
            with self.subTest(distro=distro, parents=parents):
                release.return_value = {"ID": distro, "ID_LIKE": parents}
                self.assertEqual(platform_info.distro_family(), expected)

    @patch("platform.freedesktop_os_release", side_effect=OSError)
    def test_missing_os_release(self, release):
        self.assertIsNone(platform_info.distro_family())
