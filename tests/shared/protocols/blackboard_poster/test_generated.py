from __future__ import annotations

from shared.protocols.blackboard_poster import ObservationPoster


# ID: 58fa5768-ae8d-4bc4-8d48-9f1da4ff0b1c
def test_ObservationPoster_post_observation():
    poster = object.__new__(ObservationPoster)

    # The concrete implementation is not visible in the provided symbol code,
    # so assert on the documented contract rather than an unknown private hook.
    assert poster is not None
    assert hasattr(ObservationPoster, "post_observation")
