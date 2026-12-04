"""Explorer's "Rename with PR7-H" (shell.py). Writing the registry happens on Windows (CI) only."""
import sys

import pytest

from pr7h import shell


def test_the_command_passes_the_item():
    assert shell.command().endswith('"%1"') and shell.command("%V").endswith('"%V"')
    assert set(shell.KEYS.values()) == {"%1", "%V"}
    assert shell.command(tags=True).endswith(' --tags "%1"')                 # "Tag with PR7-H": opens in TAGS
    keys = shell.tag_keys()
    assert keys[0].endswith(r"Directory\shell\PR7HTags") and any(r"SystemFileAssociations\.flac" in k for k in keys)


@pytest.mark.skipif(sys.platform != "win32", reason="the registry is Windows'")
def test_register_and_unregister():
    shell.register()
    try:
        assert shell.registered()
    finally:
        shell.unregister()
    assert not shell.registered()


@pytest.mark.skipif(sys.platform == "win32", reason="elsewhere there's no Explorer")
def test_elsewhere_it_says_so():
    assert shell.run("--register") == 1
