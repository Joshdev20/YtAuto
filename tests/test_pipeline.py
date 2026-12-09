

def test_downgrade_narration_never_mentions_the_pipeline():
    from ytauto.pipeline import Pipeline
    from ytauto.scene import Scene, StatItem

    scene = Scene(
        kind="stat",
        heading="Refill throughput",
        stats=[StatItem(value="0.04s", label="refill")],
        bullets=["Refill happens on read", "Capacity caps the burst"],
        narration="It refilled in 0.04 seconds per request.",
    )
    text = Pipeline._numbers_free_narration(scene)
    assert "0.04" not in text
    assert "run" not in text.lower()
    assert "refill happens on read" in text.lower()
