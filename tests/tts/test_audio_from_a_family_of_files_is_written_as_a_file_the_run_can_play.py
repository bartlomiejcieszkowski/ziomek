"""Audio from a family that speaks from files on disk becomes a file the run can play.

This asks both layers at once, because they disagreed once: an instance that answered its audio
together with a rate handed that pair to whoever writes the WAV file, and the pair was never audio.
"""

import base64
import io

import numpy as np
from scipy.io import wavfile

from ziomek.tts.generate import generate_wav
from ziomek.tts.voice import VoiceStateCache

RATE = 24000
SAMPLES = 4800


class FakeSession:
    """The part of the ONNX session this path touches."""

    def get_voices(self) -> list[str]:
        return ["af_heart"]

    def get_voice_style(self, voice: str):
        return {"voice": voice}

    def create(self, text: str, style):
        return np.ones(SAMPLES, dtype=np.float32), RATE


def an_up_instance():
    from ziomek.tts.engines.kokoro_onnx import KokoroOnnxInstance

    instance = KokoroOnnxInstance(model_name="kokoro-v1.0", session=FakeSession())
    instance.load()
    return instance


def test_audio_answered_by_a_family_of_files_is_written_at_the_rate_that_family_states():
    instance = an_up_instance()

    encoded, duration, sample_rate = generate_wav(instance, VoiceStateCache(instance), "The machine stops.", "af_heart")

    # Read back with scipy rather than `wave`: the audio is written as float samples, which `wave`
    # refuses as `unknown format: 3` even though it plays everywhere else.
    rate, frames = wavfile.read(io.BytesIO(base64.b64decode(encoded)))
    assert rate == RATE, "the file was written at a rate other than the model's own"
    assert len(frames) == SAMPLES, "the file does not hold the audio the model answered"
    assert sample_rate == RATE
    assert duration == 0.2
