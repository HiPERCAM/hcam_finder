"""Regression tests for the HiPERCAM setup menu."""

import json
import logging
import runpy
import tkinter as tk
from pathlib import Path
from unittest.mock import Mock

import pytest
from twisted.internet.defer import Deferred

from hcam_finder.hcam_finder import filedialog


@pytest.fixture(scope="module")
def viewer_class():
    script = Path(__file__).resolve().parents[1] / "scripts" / "hfinder"
    return runpy.run_path(str(script))["FitsViewer"]


@pytest.mark.parametrize("valid", [False, True])
def test_save_waits_for_instrument_check(viewer_class, valid):
    viewer = viewer_class.__new__(viewer_class)
    viewer.globals = Mock()
    viewer.menubar = Mock()
    viewer.target = Mock()
    check = Deferred()
    viewer.globals.ipars.check.return_value = check

    viewer.save_config()
    viewer.target.saveconf.assert_not_called()
    check.callback(valid)
    if valid:
        viewer.target.saveconf.assert_called_once_with()
    else:
        viewer.target.saveconf.assert_not_called()


def test_full_frame_save_menu(viewer_class, monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    try:
        viewer = viewer_class(logging.getLogger(__name__))
    except tk.TclError as error:
        if "display" in str(error):
            pytest.skip("Tk requires a display")
        raise

    try:
        ipars = viewer.globals.ipars
        menu = viewer.nametowidget(viewer.menubar.entrycget("Save", "menu"))
        output = tmp_path / "setup.json"
        dialog = Mock(return_value=str(output))
        monkeypatch.setattr(filedialog, "asksaveasfilename", dialog)
        monkeypatch.setattr(viewer.target, "target_position", lambda: {})

        def save_state():
            return viewer.menubar.entrycget("Save", "state")

        # Changing the binning can invalidate an otherwise valid full frame.
        assert ipars.isFF()
        ipars.wframe.xbin.set(3)
        ipars.wframe.xbin.on_key_release()
        assert save_state() == "disabled"
        ipars.wframe.xbin.set(4)
        ipars.wframe.xbin.on_key_release()
        assert save_state() == "normal"
        ipars.oscan.invoke()
        assert save_state() == "disabled"
        ipars.oscan.invoke()
        assert save_state() == "normal"

        ipars.expose.delete(0, tk.END)
        assert save_state() == "disabled"
        ipars.expose.set(0.1)
        assert save_state() == "normal"

        # Save before the binning field receives a key release.
        ipars.wframe.ybin.set(3)
        menu.invoke("JSON config")
        dialog.assert_not_called()
        assert not output.exists()
        ipars.wframe.ybin.set(2)
        ipars.wframe.ybin.on_key_release()
        assert save_state() == "normal"
        menu.invoke("JSON config")
        dialog.assert_called_once()
        assert json.loads(output.read_text())["appdata"]["ybin"] == 2
    finally:
        viewer.destroy()
