from unittest import TestCase
from unittest.mock import patch

from lutris.util import linux


class TestLinuxSystem(TestCase):
    def setUp(self):
        self.linux_system = linux.LinuxSystem.__new__(linux.LinuxSystem)

    def test_get_fs_type_for_path_uses_parent_mount_for_btrfs_subvolume_path(self):
        with patch.object(
            self.linux_system,
            "get_drives",
            return_value=[
                {"target": "/", "source": "/dev/disk0[/@]", "fstype": "btrfs"},
                {"target": "/home/user", "source": "/dev/disk0[/@home]", "fstype": "btrfs"},
            ],
        ):
            fs_type = self.linux_system.get_fs_type_for_path("/home/user/games/wineprefixes/game")

        self.assertEqual(fs_type, "btrfs")

    def test_get_fs_type_for_path_uses_deepest_containing_mount(self):
        with patch.object(
            self.linux_system,
            "get_drives",
            return_value=[
                {"target": "/home/user", "source": "/dev/disk0[/@home]", "fstype": "btrfs"},
                {"target": "/home/user/games", "source": "/dev/disk0[/@games]", "fstype": "btrfs"},
            ],
        ):
            fs_type = self.linux_system.get_fs_type_for_path("/home/user/games/wineprefixes/game")

        self.assertEqual(fs_type, "btrfs")

    def test_get_fs_type_for_path_does_not_match_partial_path_prefixes(self):
        with patch.object(
            self.linux_system,
            "get_drives",
            return_value=[
                {"target": "/mnt/game", "source": "/dev/sda1", "fstype": "ext4"},
                {"target": "/mnt/games", "source": "/dev/sdb1", "fstype": "xfs"},
            ],
        ):
            fs_type = self.linux_system.get_fs_type_for_path("/mnt/games/library")

        self.assertEqual(fs_type, "xfs")

    def test_get_fs_type_for_path_preserves_fuseblk_detection(self):
        with (
            patch.object(
                self.linux_system,
                "get_drives",
                return_value=[{"target": "/media/library", "source": "/dev/sdc1", "fstype": "fuseblk"}],
            ),
            patch.object(linux.system, "read_process_output", return_value="ntfs\n") as read_process_output,
        ):
            fs_type = self.linux_system.get_fs_type_for_path("/media/library/game")

        self.assertEqual(fs_type, "ntfs")
        read_process_output.assert_called_once_with(["blkid", "-o", "value", "-s", "TYPE", "/dev/sdc1"])


class TestSharedLibrary(TestCase):
    LINE = "\tlibfoo.so.1 (libc6,x86-64, OS ABI: Linux 3.2.0) => /usr/lib/libfoo.so.1"

    def test_new_from_ldconfig_parses_the_line(self):
        lib = linux.SharedLibrary.new_from_ldconfig(self.LINE.strip())
        self.assertEqual(lib.name, "libfoo.so.1")
        self.assertEqual(lib.path, "/usr/lib/libfoo.so.1")
        self.assertEqual(list(lib.flags), ["libc6", "x86-64", "OS ABI: Linux 3.2.0"])
        self.assertEqual(lib.basename, "libfoo")
        self.assertEqual(lib.dirname, "/usr/lib")

    def test_arch_comes_from_the_flags(self):
        self.assertEqual(linux.SharedLibrary("a.so", "libc6,x86-64", "/a").arch, "x86_64")
        self.assertEqual(linux.SharedLibrary("a.so", "libc6", "/a").arch, "i386")

    def test_libraries_with_the_same_flags_share_them(self):
        first = linux.SharedLibrary("a.so", "libc6,x86-64", "/a")
        second = linux.SharedLibrary("b.so", "libc6,x86-64", "/b")
        self.assertIs(first.flags, second.flags)

    def test_a_library_has_no_instance_dict(self):
        lib = linux.SharedLibrary("a.so", "libc6", "/a")
        self.assertFalse(hasattr(lib, "__dict__"))
        with self.assertRaises(AttributeError):
            lib.something_else = 1
