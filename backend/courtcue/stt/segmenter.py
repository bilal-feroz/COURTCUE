"""Energy-based utterance segmentation for 16 kHz PCM.

Closes an utterance after a short silence so a term reaches the lens about a
second after the speaker finishes the phrase, without waiting for a long
pause. Long monologues are cut at the quietest moment near the length limit
(not mid-word) so cues keep flowing. The noise floor adapts, so a quiet clinic
and a noisy conference hall both work.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .base import BYTES_PER_SAMPLE, SAMPLE_RATE

HOP = SAMPLE_RATE // 50  # 20 ms


@dataclass(slots=True)
class Segment:
    pcm: np.ndarray  # int16 samples
    start_s: float
    end_s: float
    speaker_role: str
    speech_end_offset_s: float = 0.0  # last voiced moment, relative to segment start


class EnergySegmenter:
    def __init__(
        self,
        silence_close_s: float = 0.6,
        max_segment_s: float = 7.0,
        min_speech_s: float = 0.35,
        pre_roll_s: float = 0.2,
        keep_tail_s: float = 0.25,
        min_threshold: float = 350.0,
    ):
        self.silence_close_hops = int(silence_close_s * 50)
        self.max_hops = int(max_segment_s * 50)
        self.min_speech_hops = int(min_speech_s * 50)
        self.pre_roll_hops = int(pre_roll_s * 50)
        self.keep_tail_hops = int(keep_tail_s * 50)
        self.min_threshold = min_threshold
        self.noise_floor = 200.0
        self._hops: list[np.ndarray] = []
        self._rms: list[float] = []
        self._voiced: list[bool] = []
        self._roles: list[str] = []
        self._pre: list[tuple[np.ndarray, float]] = []
        self._in_speech = False
        self._silent_run = 0
        self._seg_start_hop = 0
        self._hop_clock = 0  # hops since stream start
        self._carry = np.zeros(0, dtype=np.int16)

    @property
    def threshold(self) -> float:
        return max(self.min_threshold, self.noise_floor * 3.0)

    def push(self, pcm: bytes, speaker_role: str = "unknown") -> list[Segment]:
        if len(pcm) % BYTES_PER_SAMPLE:
            pcm = pcm[: len(pcm) - len(pcm) % BYTES_PER_SAMPLE]
        samples = np.concatenate([self._carry, np.frombuffer(pcm, dtype="<i2").astype(np.int16)])
        whole = len(samples) - len(samples) % HOP
        self._carry = samples[whole:]
        out: list[Segment] = []
        for i in range(0, whole, HOP):
            seg = self._step(samples[i : i + HOP], speaker_role)
            if seg:
                out.append(seg)
        return out

    def _step(self, hop: np.ndarray, role: str) -> Segment | None:
        rms = float(np.sqrt(np.mean(hop.astype(np.float32) ** 2)))
        voiced = rms > self.threshold
        self._hop_clock += 1
        if not self._in_speech:
            # Track the floor only while nobody is talking.
            self.noise_floor = 0.95 * self.noise_floor + 0.05 * min(rms, self.noise_floor * 4 + 1)
            self._pre.append((hop, rms))
            self._pre = self._pre[-self.pre_roll_hops :] if self.pre_roll_hops else []
            if voiced:
                self._in_speech = True
                self._hops = [h for h, _ in self._pre]
                self._rms = [r for _, r in self._pre]
                self._voiced = [False] * (len(self._hops) - 1) + [True]
                self._roles = [role] * len(self._hops)
                self._seg_start_hop = self._hop_clock - len(self._hops)
                self._silent_run = 0
                self._pre = []
            return None

        self._hops.append(hop)
        self._rms.append(rms)
        self._voiced.append(voiced)
        self._roles.append(role)
        self._silent_run = 0 if voiced else self._silent_run + 1
        if self._silent_run >= self.silence_close_hops:
            return self._emit(len(self._hops) - self._silent_run + self.keep_tail_hops)
        if len(self._hops) >= self.max_hops:
            # Cut at the quietest 20 ms in the last ~1.2 s and keep the rest.
            window = self._rms[-60:]
            cut = len(self._hops) - len(window) + int(np.argmin(window)) + 1
            return self._emit(cut, keep_remainder=True)
        return None

    def _emit(self, end: int, keep_remainder: bool = False) -> Segment | None:
        end = max(1, min(end, len(self._hops)))
        hops, voiced, roles = self._hops[:end], self._voiced[:end], self._roles[:end]
        start_hop = self._seg_start_hop
        if keep_remainder and end < len(self._hops):
            self._hops, self._rms = self._hops[end:], self._rms[end:]
            self._voiced, self._roles = self._voiced[end:], self._roles[end:]
            self._seg_start_hop = start_hop + end
        else:
            self._hops, self._rms, self._voiced, self._roles = [], [], [], []
            self._in_speech = False
        self._silent_run = 0
        if sum(voiced) < self.min_speech_hops:
            return None  # a cough or a click, not speech
        role = max(set(roles), key=roles.count) if roles else "unknown"
        last_voiced = max(i for i, v in enumerate(voiced) if v) + 1
        return Segment(np.concatenate(hops), start_hop / 50, (start_hop + end) / 50, role, last_voiced / 50)

    def snapshot(self, min_voiced_s: float = 1.2) -> Segment | None:
        """A copy of the utterance in progress, for an interim recognition pass."""
        if not self._in_speech or sum(self._voiced) < int(min_voiced_s * 50):
            return None
        last_voiced = max(i for i, v in enumerate(self._voiced) if v) + 1
        role = max(set(self._roles), key=self._roles.count)
        start = self._seg_start_hop
        return Segment(np.concatenate(self._hops), start / 50, (start + len(self._hops)) / 50, role, last_voiced / 50)

    def flush(self) -> Segment | None:
        if not self._in_speech or not self._hops:
            return None
        return self._emit(len(self._hops))
