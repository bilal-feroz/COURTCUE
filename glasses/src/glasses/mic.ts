// Glasses microphone → backend.
//
// The SDK delivers PCM s16le 16 kHz mono frames (~100 ms) via audioEvent.
// Each frame is copied (the host may reuse the buffer), prefixed with one byte
// for the G2 speaker classification (0 unknown, 1 self, 2 other) and sent.
// audioControl(true) is only called after the user explicitly starts or
// resumes a session; pause and end call audioControl(false).

import { AudioInputSource, AudioSpeakerRole, type AudioEvent, type EvenAppBridge } from '@evenrealities/even_hub_sdk'

const ROLE_BYTE: Record<string, number> = {
  [AudioSpeakerRole.Unknown]: 0,
  [AudioSpeakerRole.Self]: 1,
  [AudioSpeakerRole.Other]: 2,
}

export class GlassesMic {
  on = false
  framesSent = 0
  lastFrameAt = 0

  constructor(
    private bridge: EvenAppBridge,
    private send: (frame: Uint8Array<ArrayBuffer>) => void,
  ) {}

  async start(): Promise<{ ok: boolean; error?: string }> {
    if (this.on) return { ok: true }
    try {
      const ok = await this.bridge.audioControl(true, AudioInputSource.Glasses)
      if (!ok) return { ok: false, error: 'The glasses refused to open the microphone.' }
      this.on = true
      return { ok: true }
    } catch (e) {
      return { ok: false, error: (e as Error).message || 'Microphone unavailable' }
    }
  }

  async stop(): Promise<void> {
    if (!this.on) return
    this.on = false
    try {
      await this.bridge.audioControl(false)
    } catch {
      /* the host may already have closed it */
    }
  }

  handle(audio: AudioEvent): void {
    if (!this.on) return // frames after pause are never sent
    const pcm = audio.audioPcm
    if (!pcm || pcm.length < 2) return
    const frame = new Uint8Array(pcm.length + 1)
    frame[0] = ROLE_BYTE[audio.speakerRole] ?? 0
    frame.set(pcm, 1)
    this.framesSent++
    this.lastFrameAt = Date.now()
    this.send(frame)
  }
}
