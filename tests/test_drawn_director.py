import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from studio.drawn import director
from studio.drawn.make import _said


def test_director_valid_contract_passes():
    doc = {
        "narration": [
            "Earth is on trial for releasing humans.",
            "Exhibit A: our dead rovers on Mars.",
            "Sentence: keep us. Nobody else wants custody.",
        ],
        "film": {"scenes": [{"at": "Earth is", "items": [{"kind": "body", "body": "earth"}, {"kind": "body", "body": "mars"}]}]},
        "director": {
            "promise": "Why Earth gets stuck keeping humans.",
            "beats": [
                {"at": "on trial", "role": "hook", "level": 2, "contrast": "zoom_cut", "sfx": "hit", "asset": "earth"},
                {"at": "dead rovers", "role": "escalate", "level": 3, "contrast": "scale_jump", "sfx": "riser", "asset": "mars"},
                {"at": "wants custody", "role": "payoff", "level": 5, "contrast": "palette_flip", "sfx": "silence", "asset": "earth"},
            ],
            "payoff_proof": "Case-dismissed gavel stamp over Earth with custody text.",
            "loop_end": "statement",
        },
    }
    assert director.check(doc, doc["narration"], said_fn=_said) == []


def test_director_catches_unknown_body_drop_and_question():
    doc = {
        "narration": [
            "Watch Saturn crush a probe.",
            "Then it gets weird?",
        ],
        "film": {"scenes": [{"at": "Watch Saturn", "items": [{"kind": "body", "body": "saturn"}]}]},
        "director": {
            "promise": "Saturn crushes a probe.",
            "beats": [
                {"at": "Watch Saturn", "role": "hook", "level": 4, "contrast": "zoom_cut", "sfx": "hit", "asset": "mercury"},
                {"at": "gets weird", "role": "payoff", "level": 2, "contrast": "hold", "sfx": "none"},
            ],
            "payoff_proof": "Probe vanishes inside ring.",
            "loop_end": "statement",
        },
    }
    probs = director.check(doc, doc["narration"], said_fn=_said)
    codes = {p.split(":")[0] for p in probs}
    assert "BODY_UNKNOWN" in codes
    assert "DIRECTOR_ASSET_UNKNOWN" in codes
    assert "DIRECTOR_LEVEL_DROP" in codes
    assert "DIRECTOR_LOOP_QUESTION" in codes
