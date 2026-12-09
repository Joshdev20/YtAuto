

def test_derived_bullets_stay_short():
    from ytauto.scene import Scene, _bullets_from_narration

    scene = Scene(
        kind="bullets",
        narration=(
            "This simple loop represents the core of a modern server process, "
            "because the source is open, developers can optimise this logic."
        ),
    )
    bullets = _bullets_from_narration(scene)
    assert 2 <= len(bullets) <= 4
    assert all(len(bullet.split()) <= 8 for bullet in bullets)


def test_stock_relevance_requires_a_shared_tag():
    from ytauto.stock import is_relevant

    assert is_relevant("programmer typing on a laptop", "laptop, code, programming")
    assert not is_relevant("proprietary software era", "underwater, diver, ocean")
    assert not is_relevant("server room", "")
    # A shared word is not enough: the tags must read as technology.
    assert not is_relevant("windows servers humming", "window, underwater, blue, light")
    assert is_relevant("windows servers humming", "server, datacenter, technology")
