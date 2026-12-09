

def test_assembling_no_scenes_is_a_clear_error(tmp_path):
    import pytest

    from ytauto import video

    with pytest.raises(ValueError, match="no rendered scene files"):
        video.concat_with_xfade([], [], tmp_path / "out.mp4", tmp_path)
    with pytest.raises(ValueError, match="no rendered scene files"):
        video.concat_with_fades([], tmp_path / "out.mp4", tmp_path)
