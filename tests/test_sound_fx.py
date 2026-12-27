"""3D film sound: same seed gives the same array, right length, the shot table does not overlap words, the mix has the right loudness."""

import importlib
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from storyforge.toon import sound_fx as T

Q = importlib.import_module("tieng_quy_3d") if importlib.util.find_spec("tieng_quy_3d") else None  # the sound table of the film being built
needs_film = pytest.mark.skipif(Q is None, reason="the film's sound table only exists on the builder's machine (D-081)")


@pytest.mark.parametrize("fn,a", [(T.ogre_step, ("leaf_ink",)), (T.pour_water, (1.0,)), (T.jar, (130.8,)), (T.leaf, (.4,)), (T.rain_background, (1.0, "forest")), (T.market_ambience, (1.0,)), (T.cricket_ambience, (1.0,))])
def test_same_seed_gives_same_sound(fn, a):
    x = fn(*a, grain=3)
    assert np.array_equal(x, fn(*a, grain=3)) and np.isfinite(x).all() and np.abs(x).max() > 0
    assert fn is T.jar or not np.array_equal(x, fn(*a, grain=4))


def test_sound_length():
    assert len(T.leaf(.4)) == round(.4 * T.SR)
    assert T.bg_stream(1.5).shape == (2, round(1.5 * T.SR))


@pytest.mark.parametrize("note_pitch", ["c3", "a4", "a5"])
def test_string_has_correct_pitch(note_pitch):
    f, x = T.hz(note_pitch), T.zither(T.hz(note_pitch), 1.0)
    P = np.abs(np.fft.rfft(x[2400:50400] * np.hanning(48000), 2 ** 19))
    w = np.fft.rfftfreq(2 ** 19, 1 / T.SR)
    o = (w > f * .95) & (w < f * 1.05)
    assert abs(1200 * np.log2(w[o][P[o].argmax()] / f)) < 8


def test_lufs_matches_the_standard():
    x = .1 * np.sin(2 * np.pi * 997 * T.t_(5))  # BS.1770 reference: 997 Hz sine, -20 dBFS on two channels → -20 LUFS
    assert T.lufs(np.stack([x, x])) == pytest.approx(-20.0, abs=.1)


@needs_film
def test_whole_segment_has_all_frames_and_true_silence():
    shot = [{"id": "c40", "scene": 13, "length": 4.2, "lines": []}, {"id": "c41", "scene": 13, "length": 2.4, "lines": []}]
    keep = Q.AMBIENCES, Q.MUSIC_TRACKS, Q.SILENCES
    item_name = {"c40", "c41"}
    try:
        Q.AMBIENCES, Q.MUSIC_TRACKS, Q.SILENCES = [], [], [x for x in Q.SILENCES if x[0] in item_name]
        base_layer, effects, music = Q.construct(shot, 2)
    finally:
        Q.AMBIENCES, Q.MUSIC_TRACKS, Q.SILENCES = keep
    n = round((101 + 58) / 24 * T.SR)
    assert base_layer.shape == effects.shape == music.shape == (2, n)
    a = round((101 / 24 + 1.2) * T.SR)
    assert np.abs(effects[:, a:]).max() < 1e-6 < np.abs(effects[:, : a - T.SR // 2]).max()


def test_mix_has_right_loudness_and_music_yields_to_speech():
    t = T.t_(6)
    lines = np.stack([.2 * np.sin(2 * np.pi * 300 * t) * ((t > 2) & (t < 4))] * 2)
    plain = np.zeros_like(lines)
    music = np.stack([.05 * np.sin(2 * np.pi * 800 * t)] * 2)
    y, backing, _ = T.blend_down(lines, plain, plain, plain, music)
    assert T.lufs(y) == pytest.approx(-16, abs=.3) and T.true_peak(y) <= -1.5
    s = T.SR
    assert np.abs(backing[:, 3 * s:round(3.5 * s)]).max() < .25 * np.abs(backing[:, s // 2:s]).max()


@needs_film
def test_sound_table_does_not_overlap_words():
    from storyforge.toon.workshop import FILM_CONFIG, current_film, shot_table

    if not FILM_CONFIG.exists() or current_film()[0].stem != "con-quy-khong-lo":  # the sound tables under test belong to that film
        pytest.skip("another film is being built")
    try:
        shot = shot_table()[0]
    except (FileNotFoundError, KeyError):
        pytest.skip("this machine has no locked draft")
    assert Q.audit(shot) == []
    assert Q.frame(shot)[2] == sum(round(c["length"] * 24) for c in shot)
