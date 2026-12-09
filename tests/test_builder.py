import pytest

from angle_builder.builder import parse_args


def test_parse_args_accepts_target():
    assert parse_args(["windows-x64"]).output_artifact_mode == "windows-x64"


def test_parse_args_rejects_unknown_target():
    # A typo must fail here, not after syncing all of ANGLE.
    with pytest.raises(SystemExit):
        parse_args(["window-x64"])
