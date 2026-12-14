"""Tests of core/common/path_keys.py: two writings of one path compare equal."""

import ntpath
import os

from easy_saga.core.common.path_keys import make_path_key


def test_two_writings_of_one_path_have_the_same_key():
    assert make_path_key("/Rushes//scene 1/./a.wav") == make_path_key("/Rushes/scene 1/a.wav")


def test_on_windows_the_case_and_the_separators_do_not_count(monkeypatch):
    monkeypatch.setattr(os, "path", ntpath)

    assert make_path_key("C:\\Rushes\\A.wav") == make_path_key("c:/rushes/a.wav")
