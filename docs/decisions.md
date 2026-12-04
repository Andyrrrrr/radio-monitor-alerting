# Decisions

Settled questions with reasoning, so they don't get relitigated mid-build. If you're about to argue with one of these, the reasoning is here — reverse it deliberately and update this file rather than drifting.

---

## D1 — This is a hobbyist supplemental tool, not a safety system

**Decided.** Positioned explicitly and prominently as supplemental situational awareness for people who already receive notifications through official channels.

**Why:** the organizational path to making this an official notification system is an impasse, and the people involved are competent and diligent — the blocker isn't something better engineering solves. Meanwhile a hobby-grade system that becomes a load-bearing alerting path is a liability and safety problem.

**Consequences:**
- Missed detections are acceptable — the user has other notification paths. So bias toward **fewer false positives** over maximum recall.
- The `README.md` disclaimer is deliberate and blunt. Don't soften it.
- Success metric is *lead time over official notification*, not detection coverage.

---

## D2 — Voice-only; DSC and AIS are not prerequisites

**Decided.** The pipeline relies solely on voice transcription from a single channel.

**Why:** DSC (structured digital distress with MMSI and position) and AIS (vessel positions) are richer and more reliable signals, and an earlier draft prioritized them. But Parker's operational reality is that the vessels involved — small recreational craft, kayaks, jet skis, day fishermen — largely don't carry DSC-capable radios or AIS transponders. Voice on Ch 16 is what they actually use.

**Consequences:**
- Voice ASR accuracy is the critical path, not a nice-to-have.
- No RSSI available from a physical radio, so segmentation is audio-energy VAD (D5).
- Watchword robustness and hallucination filtering carry much more weight.
- DSC/AIS may be added later as supplements. Nothing may depend on them. `dsc_message` exists in the schema as an unused stub.

---

## D3 — Physical radio with a line-level USB interface

**Decided.** Kenwood NX-5200 → K1 audio adapter → USB audio interface → MacBook.

**Why:** it's the hardware available. An SDR would give RSSI, multi-channel monitoring, and DSC, and is the right long-term answer — but the POC uses what's on hand.

**Rejected along the way:**
- **MacBook 3.5 mm jack direct** — TRRS combo jack, not a line input. Needs the signal on the mic contact plus 20–30 dB attenuation plus a TRS-to-TRRS adapter, and macOS may never switch into headset mode. Too many identical-looking failure modes for someone debugging solo.
- **Cheap CM108-class USB dongles** — workable, but mic-level inputs needing an attenuator, and "line-in" labeling on budget devices is unreliable.
- **UFO202 chosen** for Parker: genuine line-level RCA inputs, no attenuator needed, class compliant, well-known quantity.

---

## D4 — Bluetooth is not a viable audio path

**Decided and closed.**

**Why, two independent reasons:**

1. **Role mismatch.** The radio's Bluetooth exists to talk to accessories — it acts as the audio gateway and expects to find a headset. **macOS cannot act as a Bluetooth audio sink** and won't present itself as a headset to another device. There's likely nothing to pair with in the needed direction. (A Linux box *can* be an A2DP sink via BlueZ, but land-mobile radio Bluetooth is typically HFP/HSP only, which is considerably fiddlier — and reason 2 still applies.)

2. **Headset audio processing would break the segmentation design.** HFP/HSP paths apply **AGC, noise suppression, and VAD**, often on both ends. Every one is hostile here:
   - **AGC destroys level calibration.** The whole VAD approach depends on a stable amplitude relationship between silence and speech. AGC pumps the noise floor up during quiet periods — precisely the signal the energy gate reads.
   - **Noise suppression attacks exactly the wrong thing.** Weak VHF signals *are* hiss with quiet speech riding on them. A denoiser trained on clean close-mic speech removes the hiss and takes the speech with it — losing the marginal distant transmissions that matter most.
   - **VAD and comfort-noise generation** can gate real content out entirely.

   Plus tandem coding (CVSD/mSBC atop already band-limited noisy narrowband FM) and silent connection drops on a system meant to run unattended for months.

**Corollary:** this reasoning also applies to the **Mac's built-in microphone**, which macOS voice-processes in some capture modes. Acceptable for building and testing the pipeline; **never for calibrating thresholds.**

---

## D5 — Audio-energy VAD with squelch closed

**Decided for the POC.** RMS gate with hysteresis, hang time, and a mandatory pre-roll ring buffer.

**Why:** no RSSI available (D2/D3). With squelch closed, inter-transmission audio is near-digital-silence, so an RMS threshold segments almost perfectly.

**Accepted cost:** signals too weak to break squelch are **completely invisible**, and those are the distant transmissions of most interest. Revisit with open squelch and Silero VAD once there's data. Log RMS and SNR on every segment so that revisit is evidence-based.

**Non-negotiable detail:** ~300 ms pre-roll ring buffer. Squelch clips the first syllable, and "Mayday" arriving as "ayday" is a thrown-away detection.

---

## D6 — Local-first ASR, cloud optional

**Decided.** `mlx-whisper` on Apple Silicon for development, `faster-whisper` as the portable deployment default, Deepgram optional.

**Why:** the listening and alerting path must work with the network unplugged. Local-first also sidesteps the question of whether shipping harbor radio traffic to a third-party API is appropriate.

---

## D7 — Pushover, not SMS

**Decided for the POC.**

**Why:** US A2P 10DLC registration is mandatory for application-to-person SMS, costs ~$44 plus monthly fees, and **takes days to weeks to approve** — it would block the POC. Unregistered traffic also gets silently carrier-filtered. Pushover works in ten minutes, and its emergency priority bypasses Do Not Disturb and re-alerts until acknowledged, which is a better fit anyway.

**Later:** a local buzzer/strobe on GPIO is the most reliable channel in the design — it depends on no internet, no carrier, no cloud.

---

## D8 — Single process for the pipeline; web app separate

**Decided.** `asyncio` coroutines with bounded queues in one process. The web app is its own `systemd` unit / process.

**Why:** Ch 16 is silent 97–99% of the time, so throughput is trivial and microservices buy nothing but debugging pain. But a hung web request must never be able to stop detection.

**Rejected:** Docker, message brokers, k8s, Celery.

---

## D9 — Append-only records

**Decided.** Corrections are `annotation` rows. Audio is SHA-256 hashed at ingest. Nothing overwrites a transcript or summary.

**Why:** an incident record from a real emergency may end up in an after-action review or a legal proceeding. Costs almost nothing now, impossible to retrofit onto a year of overwritten data.

---

## D10 — No public live feed

**Decided.** Internal crew and department access only.

**Why:** beyond privacy, a real-time public list of vessels in distress with coordinates is a lead-generation feed for opportunistic salvage and draws spectators and unqualified vessels toward active scenes. That's an operational hazard, and it's the kind of thing that gets a tool shut down permanently after one bad incident.

**If transparency is ever wanted:** delayed (24–72 h) and redacted, or aggregate statistics only.

---

## D11 — Two development rigs, per-machine calibration

**Decided.** Andy on a MOTU M2, Parker on a Behringer UFO202. Both supported.

**Why:** it's what each person has. Also a useful forcing function — it keeps device-specific assumptions out of the pipeline.

**Consequences:**
- `config/config.toml` is per-machine and gitignored; `config/config.example.toml` is the shared template.
- **Calibration values do not transfer.** Noise floor and thresholds are properties of one radio + cable + interface + knob position.
- **Corpus audio is shareable** for developing and testing segmentation, ASR, and detection — but not for deriving the other rig's thresholds.
- Segmenter changes should be checked against both rigs' audio.

---

## D12 — Incident is the top-level object

**Decided.** One real-world emergency = one `incident`, spanning many transmissions and channels. Alerts fire per incident, not per transmission.

**Why:** one mayday produces a dozen-plus transmissions over several minutes. Fifteen notifications for one event trains people to silence the app, which is worse than no system.

**Consequences:** incidents stay open and accrue; alert once on open then update in place; escalate severity but never auto-de-escalate; expose manual merge/split because correlation will sometimes be wrong.

---

## D13 — stdlib `wave` (16-bit PCM only) for Phase 0 file I/O

**Decided for Phase 0.** `FileAudioSource` and the archival writer use the
standard library `wave` module and support only 16-bit PCM WAV, refusing
other formats with a clear error.

**Why:** everything Phase 0 touches — synthetic fixtures, the corpus
recorder's output, the archival placeholder — is 16-bit PCM we generate
ourselves, so `soundfile` would be a dependency with no current payoff
(docs/conventions.md §8). The Opus/AAC archive pipeline (§5.8) needs ffmpeg
anyway and lands in Phase 3 behind the same `archive_wav` call site.

**Revisit when:** Phase 2 live capture lands (recording and resampling make
`soundfile`/`soxr` genuinely useful), or the first time someone has a real
24-bit or float WAV they need to replay. Add the dependency then; do not
hand-roll 24-bit unpacking.

*(Partially revisited with Phase 2: `soxr` was added for capture-rate →
16 kHz resampling, exactly as this entry planned. File reading stays on
stdlib `wave`, 16-bit PCM only.)*

---

## D14 — Phonetic matching is classic Metaphone plus guards, not Double Metaphone

**Decided during Phase 1 implementation.** The architecture doc originally
said "Double Metaphone (`jellyfish`)", but jellyfish does not ship Double
Metaphone — only classic Metaphone. Rather than add a dependency, the
matcher uses classic Metaphone with two guards:

1. **Code equality relaxed to edit distance ≤ 1** ("mated" = MTT vs
   "mayday" = MT — the canonical mangling the phonetic tier exists for).
2. **A Jaro-Winkler similarity floor (`phonetic_min_similarity`, 0.70)**,
   because Metaphone codes are 2-3 characters and collide absurdly on
   their own ("mud" and "mayday" are both MT).
3. **Terms with tokens shorter than `phonetic_min_token_len` (4) skip the
   phonetic pass entirely** — "cpr" is one phonetic edit from "copy", the
   most common word on a radio. Exact and fuzzy matching still cover them.

**Why not add a double-metaphone package:** the available ones are
unmaintained or heavy, and there's no evidence yet that classic Metaphone
plus guards under-performs — that evidence would come from
`scripts/evaluate.py` on the real corpus.

**Revisit when:** evaluate.py shows mangled-keyword recall is materially
worse than the false-positive cost of loosening the guards.

---

## D15 — Waveform rendering is ~40 lines of vanilla canvas, not wavesurfer.js

**Decided during Phase 3 implementation.** The incident page draws
waveforms with WebAudio `decodeAudioData` + a canvas, with click-to-seek.

**Why:** wavesurfer.js would come from a CDN (violates local-first — the
record must render with the network unplugged) or be vendored into the
repo (a 100+ kB third-party artifact nobody here can review). The vanilla
version is small enough to read in one sitting and has no dependency to
rot.

**Revisit when:** the POC proves out and the web layer graduates to a real
frontend build (the "later" PWA in the roadmap) — vendoring becomes normal
practice at that point.

---

## D16 — No-ack escalation is Pushover emergency priority, not router logic

**Decided during Phase 3 implementation.** CRITICAL alerts go out at
Pushover priority 2, which re-alerts every `retry_s` until acknowledged or
`expire_s`. The router does not implement its own re-alert timer; the
planned `escalate_after_s` config key was removed rather than shipped
unused.

**Why:** two escalation mechanisms fighting each other is how people get
trained to silence the app (D12's failure mode). Pushover's is
server-side, survives the monitoring box dying mid-incident, and is
already acknowledged-aware.

**Revisit when:** a second real alerting channel (e.g. the GPIO buzzer)
needs escalation semantics of its own — that's when a router-level
mechanism earns its complexity.

---

## D17 — No high-pass filter on the capture path; the mains pickup is self-cancelling

**Decided during the 2026-08-12 M2 bring-up**, after measuring rather than
assuming. The idle line carries 60 Hz pickup roughly 16 dB above the voice
band, which inflates `calibrate.py`'s full-band noise floor and therefore
the derived `open_threshold_db`. A 200 Hz high-pass would remove it — and
we're not adding one.

**Why:** the hum is present *only when there is no signal.* With the
squelch closed the radio's output stage isn't driving the line, so it
floats and picks up the room's 60 Hz field; the moment the squelch opens
the amp drives it at low impedance and the pickup vanishes (measured at
−92 dB or lower, versus −65 dB idle, across three independent runs). It is
exactly anti-correlated with the thing being detected, so it can never
mask speech or cost real sensitivity. The full-band floor is also the
*correct* reference for a gate that has to clear the idle line.

Filtering would have added a config knob, a divergence between the level
the VAD sees and the level of the archived audio, and a DSP stage this team
would have to maintain — to solve a problem that measurement showed does
not exist. Note the first instinct here was wrong: the hum *looked* like it
was costing ~11 dB until its behaviour during transmission was checked.

**Revisit when:** a rig shows mains pickup that *persists through a
transmission* (a mains-powered base station, or a genuine ground loop —
§3.5's isolation-transformer case). Then the hum does compete with speech,
and a filter, or better an isolation transformer, is warranted. Also
revisit if open-squelch monitoring is ever adopted (§3.6), since a
continuously driven line behaves differently.

---

## D18 — On the M2 rig, gain staging is radio-high / trim-low, inverting §3.5's default

**Decided 2026-08-12, after measuring both splits.** `docs/hardware.md` §3.5
says to set the radio to roughly 1/3 and make up the level at the interface,
to keep the radio's speaker amp out of distortion. **On Andy's M2 rig that
advice is wrong and was measured to be wrong:** the correct setting is radio
volume **3/4** with the M2 input 2 trim at **90°**.

**Why:** the dominant noise on this rig is 60 Hz pickup induced on the cable,
which enters the chain *downstream of the radio's volume control.* The
interface trim therefore amplifies signal and pickup by the same amount and
cannot improve SNR; the radio's volume knob is the only stage that moves
signal without moving the interference. Shifting gain from the radio to the
interface raised the idle noise floor from **−68.4 to −38.0 dBFS** (+30 dB,
matched by +31 dB in both the mains and voice bands) while speech rose only
~8 dB, and introduced clipping (593 samples at full scale).

That floor is not merely untidy — it is disqualifying. At −38 dBFS the
derived `open_threshold_db` is −28, which lands *inside* the observed speech
range of −25 to −40 dBFS RMS, so the gate would miss a large fraction of
transmissions. At −68.4 every measured speech second cleared the threshold by
10 dB or more.

The distortion risk that motivated §3.5's ordering is real in general but
remains **unmeasured** on this radio at 3/4 volume; quantifying THD on speech
is awkward, which is why the guidance was precautionary in the first place. A
measured 30 dB penalty outweighs a hypothetical one.

**Revisit when:** the interference source is eliminated (a different cable
route, a shielded or balanced connection, an isolation transformer), at which
point the radio's own amp becomes the noisiest stage again and §3.5's default
ordering applies. Also revisit if transcription on strong local signals is
unexpectedly mushy with no other explanation — that would be the first actual
evidence of radio-stage distortion, and the fix is a *modest* reduction with
recalibration, not a wholesale shift of gain to the interface.

---

## D19 — Parker's rig runs provisionally on a 30 dB elevated floor, accepting weak-signal loss until it is diagnosed

**Decided 2026-09-07 by Parker, measured on "Parker's Calibration Machine"
(Behringer UFO202 + Kenwood NX-5200).** Measured floor is **−38.3 dBFS**, with the
measurement conditions owner-confirmed (radio in normal monitoring state,
nothing transmitting), against the M2 rig's **−68.1** — a 30 dB gap between two rigs running the
same radio model with the squelch closed on both. Thresholds are set from
the measured number and the rig is put into service now; the gap is logged
as a defect to chase, **not** as a property of the rig.

**What this is NOT:** it is not open-squelch hiss. The first reading of this
data assumed Parker's radio had no squelch and was therefore passing
continuous hiss — but `docs/bringup-log.md` 2026-08-12 records that the
NX-5200 has no accessible squelch control on *either* rig and sits **closed**
by default. Both rigs are in the same squelch state. The 30 dB is a
difference in the rest of the chain.

**Gain staging was the first hypothesis, and the knob position falsifies it.**
The guess was that the UFO202's missing input trim forced the radio's volume
far above Andy's 3/4, lifting the radio's own amp noise. Parker's knob is
**17 of 0–31** — *below* Andy's ≈23. Comparing dynamic range rather than
absolute level: Andy gets 60.5 dB peak-to-floor (−7.6 / −68.1), Parker gets
29.1 dB (−9.2 / −38.3). **31 dB less usable range with the radio turned down
further.** Radio amp noise scales with the volume setting, so a lower knob
should yield a relatively lower floor; it does not. The noise therefore
enters **downstream of the radio's volume control** — cable, UFO202, USB
power, or charger.

**This inverts the obvious fix, and makes the rig a second instance of D18
rather than its opposite.** `input_gain_db` sits downstream of the noise and
scales signal and noise together, so it cannot improve SNR — the same
argument D18 makes about the M2's trim. The radio's volume is again the only
stage that moves signal without moving the interference, so turning it *up*
helps; ADC headroom caps that at about 3 dB (peaks −9.2, ceiling −6). Worth
taking, nowhere near sufficient.

**That measurement was run, and it clears the interface.** UFO202 alone with
nothing on its inputs: **−88.8 dBFS** (p90 −88.7), against −38.3 with the
radio connected. −88.8 is the converter's own floor and 20 dB below the
entire M2 chain. Interface, USB power and host are eliminated; **all ~50 dB
enters from the radio side of the RCA cable.** Note this does not exonerate
the radio: noise injected into its output stage *after* its volume control —
a charger, typically — would not scale with the knob and matches the data.
The remaining split is charger vs. radio-output vs. cable pickup, and the
charger A/B (battery-only, then charging) separates the first from the rest
in two 30-second runs.

**A 13 dB crest factor (peak −25.4 vs RMS −38.3) says broadband noise, not
hum,** which is consistent with amp or converter hiss and inconsistent with
a ground loop. The charger A/B test is still unrun and remains the cheapest
discriminator.

**Why we ship on it anyway:** at −38.3 the gate sits near −31, and this rig's
speech peaks measure −9.2 with speech RMS therefore near −22 to −28, so
strong local traffic clears by 4 to 10 dB and segments correctly. What is
lost is **weak and distant stations** — §3.6's hardest-to-keep class.
`AGENTS.md` states that missed detections are acceptable and the user has
other notification paths, so a usable rig with a documented blind spot beats
a rig blocked on diagnosis. **This is a provisional setting with a known
cause to find, and it should not calcify into "how Parker's rig is."**

**Two deviations from the standard offsets, both measured, both deliberate:**

- `open_threshold_db` is floor **+7** (−31.3), not the usual +10. The +10
  heuristic exists to absorb floor *variability*; this floor measured
  **p90 == median, 0.0 dB of spread over 30 s**, so 7 dB is ample margin and
  the other 3 dB buys back sensitivity on a rig that has little to spare.
- Hysteresis is **4 dB**, not 6. At 6 dB the close threshold would land on
  −38.3 — exactly the floor — and the gate would never close, running every
  segment to `max_duration_ms`.

False opens are the cheap failure here: `min_duration_ms = 600` discards
short noise blips, and `min_snr_db = 3.0` rejects noise-only segments before
ASR, so a noise-triggered open costs a log line, not a hallucinated
watchword.

**Revisit when — and this one is expected to be revisited, not filed away:**
(a) the charger A/B test runs (battery+idle vs charging+idle vs
charging+transmission, reading the `voice` and `hum` bands separately);
(b) the radio volume knob position is recorded and compared against Andy's
3/4, and a lower-knob / `input_gain_db` split is measured against the
current one — measure both splits and compare idle floors, per §3.5's
instruction not to assume which stage dominates; (c) the UFO202 is
substituted or the radio swapped, isolating which box carries the noise;
(d) `evaluate.py` on real corpus shows the miss rate is worse than "some
weak stations" — the assumption that speech RMS sits near −22 to −28 is
inferred from a single peak reading, not measured, and is the weakest link
above.

---

## D20 — Phonetic watchword guards tightened after real traffic; "mated" recall is the price

**Decided 2026-09-07**, from the first real Ch 16 traffic this project ever
processed. That single transmission produced **two CRITICAL watchword hits,
neither of which appears in the transcript**: `mayday` matched the word
**"my"** (0.80) and `going down` matched **"going to"** (0.915). Probing the
matcher afterwards found `my`, `made`, `maybe` and `media` all firing
`mayday`, and `going to` / `going in` firing `going down`. Those are among the
most common words on any radio channel.

This is the evidence D14 named as its own revisit condition, arriving from
real audio rather than from `evaluate.py`.

**Two distinct causes:**

1. **Whole-phrase similarity let one exact token carry a garbage one.**
   "going to" scored 0.915 against "going down" purely because "going"
   matched exactly. Fixed by requiring **every token** to clear
   `phonetic_min_token_similarity` (0.80) against its counterpart. Per token,
   "to" vs "down" fails and the phrase is rejected.
2. **The similarity floor was too low for 2-character Metaphone codes.**
   `phonetic_min_similarity` raised **0.70 → 0.85**.

**The cost is real, and it is the point of this entry: "mated" → "mayday" is
now missed.** That is D14's canonical example and the original justification
for the phonetic pass. Measured Jaro-Winkler against "mayday":

| Candidate | Score | Wanted |
|---|---|---|
| `may day` | 0.967 | keep ✅ |
| `mayde` | 0.893 | keep ✅ |
| `medday` | 0.800 | keep ❌ lost |
| `my` / `made` / `monday` | 0.800 | reject ✅ |
| `maybe` | 0.790 | reject ✅ |
| **`mated`** | **0.760** | **keep ❌ lost** |

**No threshold separates them.** "mated" scores *below* three of the false
positives, and "medday" ties exactly with "my", "made" and "monday" at 0.800.
Raising the floor to 0.85 was chosen because it clears the entire 0.800
collision cluster with margin.

`AGENTS.md` settles the direction: *missed detections are acceptable, the user
has other notification paths, so bias toward fewer false positives.* A matcher
that fires CRITICAL on "my" would be silenced within a day, which is D12's
stated failure mode.

**The phonetic pass still earns its place** — `mayde` (0.893) and `may day`
(0.967) get through, and there is a test pinning that. If a future change
leaves nothing passing it, delete the pass rather than keeping dead weight.

**Measured, not assumed:** all ten observed false positives are now silent,
including three verbatim transcripts from real captured traffic, while every
distress phrase still fires — those are exact matches and were never at risk.

**Revisit when:** `scripts/evaluate.py` runs on a hand-labelled corpus large
enough to measure what the raised floor actually costs in mangled-mayday
recall. Today's evidence is a handful of probe phrases and one real
transmission, which is enough to justify stopping the bleeding and not enough
to call 0.85 optimal. If real maydays are being missed phonetically, the
answer is probably a better phonetic algorithm (D14's rejected double
metaphone), not a lower floor — the floor is holding back "my".

---

## D21 — D17's hum test is necessary but not sufficient: check the gate threshold too

**Found 2026-09-10 on Parker's rig at the fire station.** The laptop was
plugged into mains rather than running on battery, and injected **8.9 dB** of
supply hum into the audio chain: idle floor **−31.8 dBFS** instead of −40.7.
The spectrum was unambiguous — 84% of the energy in mains harmonics with
**120 Hz dominant at 74.7 dB**, which is full-wave-rectified supply ripple,
not the 60 Hz-dominant ambient field pickup of D17. Unplugging the laptop
restored −40.7 (p90 == median) and dropped every harmonic: 180 Hz by 45 dB,
300 and 360 Hz by 24–29 dB, 120 Hz by 13 dB.

**D17's test was applied and passed — and the setup was still broken.** The
hum collapsed ~28 dB the instant a transmission opened the squelch (60 Hz
−36.4 → −64, 120 Hz −32.3 → −60, voice band −35.5 → −8). Exactly D17's
mechanism: high-impedance pickup on a muted output, shorted out when the
radio's output stage drives the line. It is anti-correlated with signal and
**can never mask speech**, so D17 correctly says no filter is warranted.

**But it broke the segmenter anyway, by a different route.** At −31.8 dBFS the
idle line sat **above** `open_threshold_db` (−34.1). The gate would never
close: one continuous segment, hum fed to Whisper, and the noise-floor drift
warning firing on a rig that is otherwise fine. On Andy's M2 the hum sits ~24
dB below the threshold, so this failure mode never appeared there and D17 had
no reason to consider it.

**So the hum test has two questions, not one:**

1. **Does it persist through a transmission?** (D17) If yes, it competes with
   speech — isolation transformer, or a filter.
2. **Does the idle floor stay below `open_threshold_db`?** (this entry) If no,
   the gate never closes, regardless of how harmless the hum is to
   intelligibility.

**Fix used:** run the laptop on battery. **That is a test-day answer, not a
deployment one** — a monitoring system cannot run on laptop battery
indefinitely. For permanent mains operation the answer is the one
`docs/hardware.md` §3.5 already names for mains-powered setups: a 1:1 audio
isolation transformer / ground-loop isolator inline on the RCA cable, roughly
$15. This is now the second independent measurement pointing at it — the
radio's own charger cost 7.4 dB on the same rig on 2026-09-07.

**Revisit when:** the rig runs on mains permanently, at which point the
isolator stops being optional. Also note `calibrate.py` gives no hint about
this: it reported a stable floor with p90 == median and no warning. A floor
can be perfectly stable and still be 9 dB too high.

---

## D22 — The gate measures a frequency band and a noise tail, not full-band RMS and a median

**Decided 2026-09-10**, after a mains-powered laptop put Parker's idle floor
above `open_threshold_db` (D21) and the obvious fixes turned out to be wrong
in two separate ways.

### Part 1: gate on the voice band, archive everything

`segmenter.gate_band_hz` (default `[]` = full-band, so no existing rig
changes; Parker's rig sets `[300.0, 3400.0]`).

Sub-300 Hz hum cannot mask speech — D17 established that it collapses ~28 dB
the instant the squelch opens — but it *can* sit above the open threshold and
hold the gate open forever. A marine VHF channel carries voice in roughly
300–3000 Hz, so energy outside that band is never signal. Measured on real
audio:

| | Full-band gate | Voice-band gate |
|---|---|---|
| Idle, laptop on mains | −32.1 | **−39.4** |
| Idle, clean | −38.9 | **−49.2** |
| Speech | −16.2 | −16.7 (**0.5 dB cost**) |

**A high-pass filter was considered and rejected.** It measured slightly worse
(−39.8 vs −39.4 on the hum), needed a hand-written biquad because `scipy` is
not a declared dependency, and carried filter state across frames. Band
energy is stateless, vectorised, and says what it means.

**The archived audio is never filtered.** It is evidence (AGENTS.md), and a
human listening back must hear what the radio produced. Only the gate and the
noise-floor estimate see the band. `Transmission.rms_dbfs` is therefore
reported in the gate's domain so `est_snr_db` doesn't mix domains and
silently inflate — but `peak_dbfs` stays on the raw audio, because clipping
happens at the ADC and a band-limited reading would hide it.

**This does not contradict D17.** D17 asked whether a filter helps
*intelligibility* and correctly answered no. This is a gate-path measurement
change for a reason D17 never considered.

### Part 2: `calibrate.py` was measuring the wrong window, and always had been

**The first attempt at Part 1 failed**, and the failure is the more valuable
half of this entry. Thresholds derived from the band-limited *median* still
jammed the gate: every segment ran to `max_duration_ms`.

Cause: **`calibrate.py` measured 100 ms windows while the segmenter gates on
`frame_ms` (20 ms) windows.** Short windows average less noise, so their tail
is far higher — the same idle line reads:

| Window | median | p90 | max |
|---|---|---|---|
| 100 ms | −40.0 | −40.0 | −39.9 |
| **20 ms** | −40.4 | **−37.0** | **−34.9** |

A close threshold of −36.8, derived from the median, sat *inside* that 5 dB
tail and was crossed ~1.5 times a second. Since the gate closes only after
`hang_ms` of **continuous** quiet, every crossing reset the timer and the gate
never closed.

**Two changes:**

1. `calibrate.py` now measures at `segmenter.frame_ms`, so the number it
   prints means the same thing the gate will measure.
2. Thresholds derive from the **tail**, not the median:
   `close = max_idle_window + 2 dB`, `open = close + 4 dB`. What matters for
   closing is the loudest window the idle line produces, not its average.

**This bug predates today and affects full-band rigs too.** It was invisible
while margins were wide. ⚠️ **Andy's M2 close threshold (−64.1) was derived
as median + 4 dB from a 100 ms measurement and has never been checked against
a 20 ms tail** — it may be sitting inside one.

**Revisit when:** `frame_ms` changes (the thresholds are tied to it now), or a
rig runs long enough to show idle windows louder than the 30 s calibration
sample saw — the tail is an extreme-value estimate, and 30 seconds of it is
thin. If segments start running to `max_duration_ms`, that is this failure
returning and the answer is a longer calibration run, not a lower threshold.

---

## D23 — No ground-loop isolator for now; the hum is only present when the line is muted

**Decided 2026-09-10**, after D21 found a mains-powered laptop injecting
8.9 dB of supply hum and D22 fixed the gate. The obvious next step was the
1:1 audio isolation transformer `docs/hardware.md` §3.5 recommends for
mains-powered setups (~$15). We measured what it would actually buy, and the
answer is: nothing that matters today.

**The hum exists only while the radio's output is muted.** Measured through a
real transmission on 2026-09-10:

| | Idle (squelch closed) | During voice |
|---|---|---|
| 60 Hz | −36.4 | **−64** |
| 120 Hz | −32.3 | **−60** |
| Voice band | −35.5 | −8 to −17 |

~28 dB of collapse the instant the squelch opens — D17's mechanism exactly:
high-impedance pickup on a floating line, shorted out when the output stage
drives it. **So the hum never appears in the audio the transcriber sees.**
Transcription quality on this rig is set by the RF path, not by the laptop's
power supply.

**A measurement error worth recording**, because it nearly produced the wrong
conclusion: a sample taken shortly after the voice ended was initially read as
"squelch open, no voice" and showed the hum apparently *not* collapsing. Its
spectrum was identical to the muted line — same harmonics, spectral flatness
0.010 vs 0.008 — because the squelch had already closed. **On this rig,
"shortly after a transmission" is not a squelch-open sample.** Check the
spectrum before assuming which state a quiet stretch is in.

**Why the isolator is not needed now:**

- The gate problem is solved by band gating (D22), not by removing the hum.
- Thresholds are calibrated to the worst case (laptop on mains), so the rig
  works in either power state with no re-tuning.
- The hum is absent from every transmission, so it costs no transcription
  accuracy.

**What is given up, stated so nobody assumes it is free:**

- **Headroom.** Band-limited idle floor is −39.8 against an open threshold of
  −28.9 — about **11 dB**. An isolator would restore ~13 dB of that. A
  different laptop, outlet or added charger could eat the margin and jam the
  gate again.
- `est_snr_db` is referenced to a hummy floor and so reads pessimistic. That
  errs safe, and the metric is already known not to measure intelligibility.
- The noise-floor drift warning fires whenever the power state changes.

**Revisit when:** (a) the rig runs **unattended** — an 11 dB margin that a
swapped power brick can eat is not acceptable for a system nobody is watching,
and that makes the isolator a Phase 4 item; (b) `calibrate.py` shows the
band-limited floor creeping toward −28.9 after any change to the power setup —
re-running it is the 30-second early warning; (c) the rig moves to a mains
supply with a worse ground path than this one.

---

## D24 — A stalled capture kills the process; the supervisor restarts it

**Decided 2026-10-09**, building toward the unattended week-long run.

**The failure this exists for:** on 2026-09-23 the USB interface vanished. The
pipeline **stayed alive, logged nothing for ~50 minutes**, and later flushed a
stalled buffer as a bogus transmission timestamped 47 minutes in the past. The
noise-floor drift warning did not fire, because it only fires when the estimate
**moves**, and a dead stream moves nothing. Only a side check — opening the
device directly — caught it.

**Decision:** the pipeline now runs a `capture_watchdog` task that asserts
audio **frames are still arriving**, and raises `CaptureStalled` if none arrive
for `[health].capture_stall_s` (default 30). That propagates out of the
TaskGroup and exits the process non-zero.

**Why crash instead of reconnect in-process.** `LiveAudioSource` already has
reopen-with-backoff logic, and it did not save us: the stream did not error, it
simply stopped delivering. In-process recovery means more paths, more states,
and more ways to half-work — and the half-working state is the dangerous one,
because it looks healthy. A crash plus `systemd Restart=always` is **one
mechanism that covers USB dropout, power loss and an unplugged cable**, and it
cannot half-work. The operator has said explicitly that missing transmissions
during a restart is acceptable; silent failure is not.

**Why frames, not audio level.** Silence on Ch 16 is *quiet frames*, not an
absence of frames — the channel is quiet for hours at a stretch (0.3–1.4
transmissions/hour). Gating on level would fire constantly; gating on frame
arrival is unambiguous. `stats.last_frame_at` is **monotonic**, so a clock step
cannot fake liveness.

**Scope, deliberately narrow:** armed for live sources only (`source.name ==
"live"`), and disarmed as soon as ingest finishes — a file source ending is not
a stall. The first draft got this wrong and the quiet-channel test caught it.

**Amendment 2026-10-09 (late): say so on the way down.** The first version relied on
the restart's "started" notice to tell the operator. That fails exactly when it
matters: on a laptop with no supervisor, or with a device that never returns,
there is no restart, and the operator learns of it from a missing daily check the
next morning. Both stall paths now send a notice before exiting, drained by the
shutdown path. Found when the interface came unplugged at the end of a session
and nothing said so.

**What this does NOT cover,** and is still Phase 4 work: a radio that is
powered off or tuned away, an antenna knocked loose, or a channel changed by a
passer-by. All of those deliver perfectly good frames of silence. The
"no transmission in N hours" alert is what catches them.

**Revisit when:** restarts become frequent enough to lose meaningful traffic —
at which point the fix is to find out why capture keeps dying, not to soften
the watchdog.

---

## D25 — faster-whisper is viable for deployment: it recovers what MLX drops, and hallucinates more on noise

**Measured 2026-10-09** over **20 real transmissions (148 s)** — the Coast
Guard assistance case of 2026-09-23 plus the MCS 2000 bring-up traffic. First
time `faster-whisper` has ever processed real audio on this project; it was not
even installed in the dev venv until this session.

**Speed, same machine (M-series CPU, int8):** MLX **9.1× realtime**,
faster-whisper **3.2× realtime**. Both are far faster than needed at
~1 transmission/hour. Not a selection criterion.

**Agreement:** only **2 of 20 transcripts identical** — both of those the
cleanest recordings (SNR 54 and the one unambiguous sentence). On marginal
audio the engines diverge substantially, so **they are not interchangeable and
transcripts are not comparable across engines.** Any WER or precision/recall
baseline must record which engine produced it.

**faster-whisper is better where it matters most.** On two transmissions MLX
emitted only `"!"` and faster-whisper recovered real content, including
`"...off of Lopez Island, this is United States Coast Guard on channel 1-6"` —
**a position**, which is exactly the information a distress case turns on.

**And worse in a way the project already defends against.** On two
transmissions where MLX correctly produced nothing, faster-whisper produced
hallucination loops (`"Uh, uh, uh, …"`, `"sail, sail, sail, …"`) and took
**9.1 s and 6.0 s to decode 1.9 s and 2.5 s of audio** — runaway decoding, a
latency risk as well as a content one. `max_repeat_tokens = 3` catches both
cases before detection, which is the gate doing its job.

**Decision:** faster-whisper is fit for the x86 deployment host, as
`docs/conventions.md` §5 already assumed. The hallucination gate is
**load-bearing for it in a way it is not for MLX** — do not weaken
`max_repeat_tokens` without re-running this comparison.

**Open:** neither engine is validated against ground truth, because nobody has
hand-labelled `data/labels.jsonl`. This compares engines to each other, not to
what was actually said. The recordings all exist, so the labelling is still the
cheapest accuracy work available.

**Revisit when:** labels exist (then measure WER properly), or when the station
host is running and latency under real load can be measured on the N100 rather
than inferred from a Mac.

---

## D26 — Telegram carries the recording and the transcript in one message

**Decided 2026-10-09**, superseding Pushover as the primary carrier for this
site and replacing `scripts/notify_transmissions.py`.

**The problem.** Transcripts at this site are wrong in exactly the places that
matter — vessel names came through as "Sir Muggis", "Sir budget", "For budget"
and "For much assistance" for a single vessel; channel numbers and positions
mangle routinely. Then on 2026-10-09 a transmission at **58.7 dB SNR** was
unintelligible to **both ASR engines and to the operator's ear**. The recording
is the evidence and the transcript is a convenience layered on it (AGENTS.md);
an alert carrying only the convenience is the wrong way round.

**Why not Pushover plus a link.** Pushover attaches **images only**, so audio
has to live behind a URL. That URL points at the machine serving it, so it
works on station wifi and fails on cell data. Fixing that means Tailscale on
both ends, or exposing recordings publicly — more moving parts, and the second
is unacceptable for recordings of real people.

**Why Telegram.** `sendAudio` takes a **caption**, so one notification is the
recording plus the transcript, playable inline with a scrubber. Outbound HTTPS
only: no inbound ports, nothing exposed, works anywhere the host has internet.
Files are ~30 KB.

**What is given up, stated plainly:** Pushover's **emergency priority** —
bypassing Do Not Disturb and re-alerting until acknowledged — has no Telegram
equivalent. That mattered a great deal in D16. It does not matter *here*,
because the operator's phone is **never** on Do Not Disturb and is always set
to ring. **If that ever changes, this decision has to be revisited**, because
nothing else in the system will wake someone who has silenced their phone.
Pushover remains implemented and config-selectable for exactly that reason.

**Scope limit, enforced by configuration and stated in the channel's own
docstring:** this sends **audio off-box**. Marine Ch 16 is public broadcast
traffic and the operator has accepted that explicitly. The fire/EMS audio in
`data/corpus-fire/` is **not** — addresses and patient details are plausible
there. Never point this channel at a rig monitoring anything but marine.

**Rejections are sent, and labelled.** The bring-up script this replaces pushed
a hallucination (`! ! ! ! ! ! !`) to the phone with no indication the pipeline
had thrown it out. Per-transmission notifications now carry the gate's verdict
with them — a rejected transcript still reaches the phone, because the radio
really did hear something, but it says so.

**Off by default** (`notify_every_transmission = false`). It is a monitoring
aid, not the distress path, and a feature that sends audio off a machine should
never switch itself on.

**Revisit when:** the operator's phone habits change; a weeklong run shows the
message volume is too high to stay useful; or Telegram's availability becomes a
dependency worth escaping (ntfy, self-hosted, is the fallback).

---

## D27 — The unattended host is an x86 N100 mini PC with Intel wifi, not a Raspberry Pi

**Decided 2026-10-09** with the operator, for the week-long monitoring run.

**Why x86.** `docs/conventions.md` §5 already commits the deployment target to
x86 Linux, and `faster-whisper` — the deployment ASR engine — is built around
x86 vector instructions. On a Pi 5 the likely outcome is dropping to `base.en`
to stay near real time; on an N100, `small.en` runs comfortably faster than
real time. Price is a wash (~$140–170 complete either way once a Pi has its
PSU, cooler and storage), an NVMe drive removes the SD-card corruption that
unattended Pis die of, and one fewer platform (no ARM Linux) has to be kept
working alongside macOS.

**Constraint worth the decision: Intel wifi (AX101 / AX201), not Realtek
RTL8821CE.** The station has wifi only and no ethernet, so the wireless chip is
load-bearing rather than incidental, and Realtek parts are a recurring Linux
problem. If a listing does not name the chipset, assume Realtek.

**What the operator waived, recorded so it is not rebuilt later.** A UPS is not
needed — loss of power is acceptable provided the system **starts working again
by itself**; the database is already WAL, so a cut loses at most the last
transaction and does not corrupt it. Missing a transmission during a power or
internet outage is acceptable. That is the framing in AGENTS.md (missed
detections are acceptable; silent failure is not) and it is why D24 chose
"crash and let the supervisor restart" over in-process recovery.

**The interface stays at the station** (the UFO202), so the laptop rig is not
disturbed.

**Revisit when** the faster-whisper latency on the real host is measured
rather than inferred from a Mac (D25), or if station networking changes to wired
ethernet (which would relax the wifi-chipset constraint).

---

## D28 — Delivery goes through a non-blocking outbox; a hung stage restarts the process

**Decided 2026-10-09**, building the last pieces of the unattended week.

**The problem this found.** Notifications were awaited **inline in the
transcription stage**. On the station's wifi, a drop would make every Telegram
upload block for its full 15 s timeout, so real traffic would sit untranscribed
behind a dead network until the bounded queue filled and dropped it. Adding
retries inside the send would only have made that worse. The retry design had to
start by getting delivery out of the pipeline's way.

**Decision.** `alerting/outbox.py`: the pipeline `submit()`s and moves on; one
background worker delivers in order, retrying with exponential backoff. This is
"ingest never blocks" (AGENTS.md) applied to delivery. Properties, each chosen
for a reason:

- **FIFO** — after an outage the operator reads the day back in sequence.
- **Urgent items jump the queue and interrupt a backoff wait.** A distress alert
  must not wait behind the retry of a routine push. A distress alert whose first
  attempt failed retryably is re-submitted urgently.
- **Bounded; the oldest routine item is dropped on overflow, loudly.**
- **Gives up after `retry_window_s` (30 min).** A notification hours old is
  noise; the recording is archived, so nothing is lost, only not pushed.
- **Never retries a permanent failure** (`AlertResult.retryable`): a rejected
  token fails identically forever, and retrying hides the configuration error
  behind a delay. 429 and 5xx retry; 400/401/403/404 do not.
- **Reports the gap when it ends.** One notice says how long delivery was down,
  how many arrived late and how many gave up. Delivery that silently fell behind
  is the quiet dishonesty the project exists to avoid.

**Hung stages.** `StageTracker` records when ASR or detection entered a call; one
stuck for more than `heartbeat_timeout_s` (120 s) raises `StageStalled` and the
process exits — the same crash-and-restart rule as D24. "Busy for too long" and
not "no output recently", because on this channel a healthy stage produces
nothing for hours. faster-whisper has already shown 9 s to decode 1.9 s of
audio (D25), so a model that hangs outright is plausible.

**Restart notices and the daily check.** A "started" notice is the only sign,
after a power cut, that the system recovered by itself; it is suppressed within
10 minutes of the previous one so a crash loop cannot bury the one that matters.
The daily check reports being alive **as a fact**, because on a channel this
quiet "nothing happened" and "nothing works" look identical, and sending it
through the real delivery path is also the end-to-end test of that path. Both
read their last-sent time from the database, not memory, so a restart cannot
forget it already sent today's.

**What this does not cover.** A hang in the watchdog task itself; a process that
is alive but whose notifications are all being dropped (the daily check would
simply stop arriving, which is the signal); and `WatchdogSec=` / `sd_notify`,
which would let systemd kill a hung-but-alive process and is not used.

**Revisit when** a week of real traffic shows the outbox dropping or abandoning
more than a handful, or when restarts under systemd prove frequent enough to
lose meaningful traffic.

### D27 addendum — 2026-10-09 (evening): what the shopping turned up

**Status: the purchase is undecided.** The operator is waiting on a seller's answer.
Recorded so the next session does not redo this research.

**16 GB of RAM is not needed.** D27 and the first shopping list assumed 16 GB
without measuring. Measured the same day: `faster-whisper` `small.en` (int8) peaks
at **1.16 GB** resident while transcribing a 2-minute clip. 8 GB is ample, and
buying 8 GB is the cheapest way to stay under budget. Disk is similarly small
(~40 KB per recording; Ubuntu ~10 GB), so 120 GB is plenty.

**The "$140-170 for an N100" figure was unverified and looks stale.** It came from
memory. Live search results put 16 GB N100 boxes at roughly $130 to $250 and
rising, and no sub-$150 listing could be confirmed.

**A refurbished x86 business mini PC is an equally valid host.** The real
requirement in D27 was "x86 with Intel wifi", not "N100". A candidate:
**HP ProDesk 600 G3 Desktop Mini**, 6th-gen i5-6500T (AVX2, which the ASR engine
wants), NVMe, ~$154 on eBay Refurbished with a 1-year warranty. Caveats found:

- **Wifi was an optional factory extra** on this model, so a listing saying
  "built-in WiFi" proves nothing about the chip. HP's own spec sheet lists only
  **Intel** cards (8265, 7265, 3168, 7260), which is good, but refurbishers also
  fit their own "WiFi 5/6 kits", some Realtek (e.g. RTL8852BE), which is the
  risky kind on Linux. The card also needs its two internal antenna leads
  connected, and a refurb can ship without them.
- **The safety net:** the wifi is one M.2 2230 card held by a single screw. A
  known-good Intel 8265 plus HP's antenna leads is roughly $10-15, so a bad card
  is a small fix, not a return.
- The item-specifics block of a variation listing ("up to i7, 32 GB") does not say
  which configuration the displayed price is for.
- The `Accessories: None` field raised the question of whether the power brick is
  included; ask before buying.

**Questions to put to the seller:** which wifi card is installed (Intel 8265 or
other), whether the antenna leads are connected, whether the power adapter is
included, and which option the quoted price covers.

**On arrival either way:** `lspci -nn | grep -i network`. Intel: keep it.
Realtek: return it, or on an HP mini swap the M.2 card.

---

## D29 — A narrow ignore list for measured fuzzy/phonetic false positives

**Decided 2026-10-12**, from the first real traffic on the station rig.

**The evidence.** Replaying all 54 stored real transcripts through the matcher
found exactly three non-exact hits, and **all three were false positives**:

| Matched text | Against term | Pass | Score |
|---|---|---|---|
| `around` ("coming around Mendoza") | `aground` | phonetic | 0.957 |
| `boat in the water` ("put your boat in the water") | `dead in the water` | fuzzy | 0.824 |
| `go down` ("Japan, go down") | `going down` (CRITICAL term) | fuzzy | 0.824 |

Two of them opened WATCH incidents live on 2026-10-12, within an hour of each
other.

**Their cost was low, and that shaped the fix.** The detector already caps every
non-exact hit at WATCH (architecture §5.5), so even the one that matched a
CRITICAL term could only ever have produced a console-level WATCH. None reached
the operator's phone beyond the normal per-transmission message. This is noise
reduction, not a safety fix, and it is sized accordingly.

**Decision.** `[detect] fuzzy_ignore_phrases`: specific normalized windows that can
never be a fuzzy or phonetic hit. Defaults to the three above.

- **Exact matches are never affected.** The exact pass runs first, so a real
  "aground", "dead in the water" or "going down" still fires. A test asserts it.
- **Deliberately not the `suppress` list.** `suppress` drops every hit in a
  transcript containing a routine phrase; putting "around" there would hide a real
  mayday that happened to mention it. A test asserts a mayday containing "around"
  still fires.
- **Narrow on purpose.** It names windows, not families, so an ASR mangling of a
  real term still gets through ("dad in the water", "a ground" both still match).
- **Every ignore is logged** (`watchwords.window_ignored`, only when the window
  *would* have been a hit), so the log is the review queue for the list.

**What it does not fix.** It is reactive: it only removes false positives already
observed. "ground" is not on the list, and "we are on the ground" still produces a
phonetic WATCH on "aground" — left alone because it has not been seen in real
traffic, and a list built from speculation grows without bound. The class-level
fix for phrases ("boat" vs "dead") is a per-token similarity check on fuzzy hits,
as D20 did for the phonetic pass; it would not have caught "go down", where
"go"/"going" are similar and "down" is identical. Still open and still unbuilt.

**Revisit when** the list grows past roughly a dozen entries (the approach is then
wrong and the matcher's thresholds need rethinking), or an ignored window turns
out to have hidden a real distress call.

### D27 addendum 2 — 2026-10-12: candidates evaluated, and how to choose

**Still undecided.** Recorded so the next session starts from the answer, not the search.

**Candidates, in the order the operator found them:**

| Candidate | Price | Verdict |
|---|---|---|
| HP ProDesk 600 G3 Mini, i5-6500T (eBay Refurbished) | $154 | Seller confirmed a "Wi-Fi 5" card and power cables; chip and antennas still unanswered |
| Generic "HP Mini Desktop, up to i5 8th gen" | $139 | **Passed.** Names no model, so the wifi hardware cannot be checked |
| NIMO MPL1P, N100, 4 GB, 128 GB | $89.99 | **Passed unless the seller names the wifi chip.** Obscure brand, RAM is soldered, so the wifi probably is too and could not be swapped |
| Dell OptiPlex 3050 Micro, i5-7500T, 8 GB, 250 GB (Marketplace, Lynnwood) | $100 cash | **Conditional.** Listing never mentions wifi, and wifi was an optional add-on on this model, so there may be none. In-person pickup allows a test — see below |
| **HP EliteDesk 800 G3 Mini DM 35W, i5-6500T, 8 GB, 256 GB NVMe, "Wi-Fi"** (eBay, seller fortex24) | **$81.99 or best offer** | **Best so far.** Named model, a photo of the unit's own BIOS screen (June 2023), adapter visible in the photos. Used, so less return protection; chip and antennas unconfirmed |

**A correction worth keeping: "W/AC" in an eBay title means "with AC adapter", not
wifi.** One search summary got this wrong. A listing titled "...No-WiFi HDMI W/AC"
shows the two are independent.

**Every candidate must clear the same three questions**, put to the seller before
buying: which wifi card is installed (Intel 8265 / 7265 / 3168 or another brand);
are the internal antenna leads connected; is the power adapter included, and what
is the return policy. On arrival, `lspci -nn | grep -i network`: Intel, keep it.

**The test that removes the uncertainty for an in-person purchase:** bring a
bootable Ubuntu USB stick, boot the machine from it at the seller's, run
`lspci -nn | grep -i network` and try joining a phone hotspot. Five minutes, and
it replaces every unknown above. Cash-only, no-warranty sales make this the only
protection there is.

**If a unit has no wifi or the wrong chip:** HP and Dell minis take the card in one
M.2 2230 slot, so an Intel 8265 plus antenna leads is roughly $10-15. A USB wifi
dongle also works but is one more thing to fail unattended, which is what this
project is trying to avoid. And ask whether the station has an ethernet jack near
the radio: that removes the question entirely and would make almost any of these
suitable.

**Selection rule:** among units that clear the three questions, take the cheapest
with a return window. Price differences here ($82 to $154) are smaller than the cost
of a week lost to a wifi chip that does not work on Linux.

---

## D30 — Coordinates spoken on the radio become a map link beside the transcript

**Decided 2026-10-12**, at the operator's request: if a position is called out,
show where it is without having to write it down and type it into a map.

**What it does.** `detect/position.py` finds latitude/longitude pairs in a
transcript and the per-transmission Telegram message gains a line like
`📍 48.7459°N 122.5709°W (read from the transcript, check it against the recording)`
and a Google Maps link, **above** the transcript so a caption cut at 1024
characters cannot push it off the end. Pure functions: no network, no LLM, so it
works with the network unplugged (AGENTS.md constraint 5).

**The central judgment call: a wrong pin that looks confident is worse than none.**
Numbers are the weakest thing the transcriber produces: on 2026-09-07 "one two two
degrees" came back as "one, two, two screens". So every choice leans toward finding
fewer positions rather than inventing them:

- **Both axes required**, each ending in a hemisphere. A lone "48 degrees north" is
  not a position.
- **Ranges checked** (latitude <= 90, longitude <= 180, minutes and seconds < 60).
- **Something must say a number is a coordinate**: a degree sign or word, minutes,
  or decimal places. "Channel 16 north" cannot qualify.
- **Always labelled as read from the transcript**, with the parsed values shown, so
  it can be checked against the recording beside it.
- **`[position] expected_area`**: a position outside the box is shown but flagged
  "probably misheard", **never silently dropped**. A real call from far away must not
  vanish, and a "122 degrees EAST" misheard from west is exactly what this catches.
- Not read from a transcript the confidence gate rejected: that text is a suspected
  hallucination.

**A bug the tests caught before it shipped.** The first version turned every hyphen
into a space, which deleted the minus sign: `48.7459, -122.5709` came back with
longitude **+**122.57, a pin in Siberia. Hyphens now split only words
("forty-eight"). It is now a named regression test.

**Formats handled:** written (`48°44'45.2"N 122°34'15.3"W`, degrees and decimal
minutes, decimal degrees with a hemisphere, a signed decimal pair) and spoken as a
transcriber writes it: digits (`48 degrees 44 minutes north`), digit-by-digit words
(`four eight degrees four four decimal two minutes`), compound tens (`forty-eight`),
`one hundred twenty-two`, and comma-split digits. 17 real transcripts, including the
tug-and-sailboat exchange full of "north of ... Island", produce no position.

**Honestly untested on a real call.** Nobody has spoken coordinates on the channel
since this was built, so it has been verified against synthetic transcripts and
real non-position traffic, not a real position report. The first real one is the
actual test.

**Not done, deliberately:** the incident-alert body (`format_body`) does not carry
the link, though the LLM tier can extract coordinates. Only the per-transmission
message does. Positions are logged (`position.found`) but not stored as rows.

**Revisit when** the first real position call shows what the transcriber does with
it, which will say whether the number-word handling needs to grow or shrink.


### D30 addendum — 2026-10-17: the first real position call, and what it showed

A Coast Guard urgent broadcast at 17:07 PT spoke a position. Two things stopped the map
link, neither fixed yet (see `status.json` known_issues). (1) The broadcast opens with a
26 s steady tone that Whisper wrote as "on, on, on, on, on, on", so the repeated-token
gate rejected the whole transcript and position parsing never ran. (2) Even on the full
text the parser found nothing: the numbers came out as comma-separated chunks
(`4810, 701, 1224, 6, 707, 0, 2`, meaning 48 10.701 N plus a scrambled longitude),
a shape the parser does not handle. It did correctly ignore a 10-digit phone number
read out in another transmission. So the "number-word handling" question above is
answered: it needs to grow, against real output, not synthetic.

## D31 — The host's disk must unlock without a person at the keyboard

**Decided 2026-10-20**, after the first real boot of the station host.

**The problem.** The Ubuntu installer's Storage step offered LUKS disk encryption and it
was ticked. Every boot then stopped at "Please unlock disk dm_crypt-0:" and waited for a
passphrase typed at a console. A power cut, the commonest failure this host will meet,
would leave it dead at that prompt indefinitely, with no notification, since the
notifier is part of what never started. That is the silent-failure outcome AGENTS.md
ranks worst.

**What we did.** Kept the encryption but added a key file so the disk unlocks itself:
`/etc/luks-keyfile` (root-only), a second LUKS key slot, `/etc/crypttab` pointing at it,
`KEYFILE_PATTERN` plus `UMASK=0077` so the copy inside the startup image is mode 600,
`update-initramfs`, and a verified reboot with nobody at the keyboard. The typed
passphrase stays as a fallback slot, so a mistake cannot lock the operator out. The
exact commands are in `deploy/README.md` section 0b.

**The cost, stated plainly.** Anyone who takes the disk can read it: the key file's
copy sits in `/boot`, which is not encrypted. On this host the disk holds a Telegram bot
token and the station wifi password. That is inherent to any host that restarts
unattended with encryption, not a bug. The channel carries only public Ch 16 traffic
(the operator's scope decision in D26), and the bot token can be revoked from
@BotFather if the host is ever lost.

**Rejected:** a network unlock server (tang/clevis). Right for a larger shop; too many
moving parts for a team of non-developers, and one more thing that must be up for the
host to boot. **Also available, and cleaner:** reinstall without encryption. It costs
about 40 minutes and a repeat of the wifi setup; we chose the key file to keep a
working host. **Revisit when** the host is rebuilt: leave the box unticked and none of
this is needed.

## D32 — Wifi on the host is started by our own small service, not by netplan

**Decided 2026-10-20.** On the HP mini (Intel 8265, kernel 6.8, Ubuntu Server 24.04.5)
netplan's own wifi unit never started. `netplan apply` failed with a dependency error,
the journal showed systemd timing out after 90 s waiting for the network device unit
`sys-subsystem-net-devices-wlp1s0.device`, and that unit stayed `inactive (dead)` while
udev reported the device correctly tagged. We did not find the cause: re-triggering
udev, regenerating netplan and rebooting changed nothing, and a hand-started
`wpa_supplicant` on the same interface worked first time.

**What we did.** `deploy/systemd/vhfwatch-wifi.service` runs
`wpa_supplicant -i wlp1s0` directly (after `deploy/vhfwatch-wait-wlan.sh` waits up to
90 s for the adapter to appear at boot), with `Restart=always`, and
`/etc/systemd/network/30-wifi.network` makes `systemd-networkd` ask for an address.
Verified by a reboot, and by a clean shutdown, power removed, the host carried to
another room and powered up there: it rejoined without help. An abrupt power pull has
not been tried yet. Netplan is not used for wifi on this host.

**The time sink worth remembering.** For hours the real fault looked like a
broken adapter, then an empty scan looked like missing antennas. It was a typo: the
network's name is in capitals and the file had it in lowercase (`STATIONNET` vs
`stationnet`). Wifi names and passwords are
case-sensitive, and `wpa_supplicant` reports `SCANNING` forever instead of saying "no
such network". Always compare against `wpa_cli ... scan_results` first.

**Revisit when** the cause of the dead device unit is found, or on a newer Ubuntu where
netplan wifi works here; then the service can be deleted. A Realtek card would be a
different story (D27 rule: Intel only).

## D33 — Per-transmission Telegram messages are silent; only incident alerts ring

**Decided 2026-10-25.** Captains want to be able to read all Ch 16 traffic in Telegram
but have their phone sound only when the program is confident something is wrong.
Telegram has no setting that filters notifications by message content (its controls
are per chat), so the program decides instead: `send_audio` (every transmission) sets
the Bot API's `disable_notification`, while `send` (incident alerts) does not. Config:
`[alerting.telegram].silent_transmissions`, default `true`.

**What rings is unchanged:** only incidents routed by `channels_critical` and
`channels_urgent`. WATCH goes to the console only, in keeping with the bias toward
fewer false positives. The LLM never gates a ring (AGENTS.md constraint 6).

**Limits:** the flag is per message, so a chat muted on the phone silences the alerts
too; captains must leave the chat unmuted. Telegram cannot break through iPhone Do Not
Disturb or Focus. Both belong in whatever is said to captains.

**Rejected:** two chats (all traffic / alerts only). More reliable against muting, but
one more chat ID, one more thing to explain, and a second send path. **Revisit when**
captains mute the chat and miss alerts: the two-chat split is the fix.

## D34 — Calls that name an out-of-area station are capped at WATCH

**Decided 2026-11-02**, at the operator's request. The station hears Ch 16 traffic from
Victoria and Seattle that the fire boat cannot respond to, and those calls were ringing
the phone as URGENT.

**What it does.** `[detect] out_of_area_phrases` (default `["victoria coast guard",
"victoria traffic"]`) is matched against each transcript, as whole words on normalized
text. A hit lowers the detection's severity to WATCH if it was higher. WATCH routes to
the console only, so the phone does not ring.

**What it does not do.** It never drops anything: the detection row, the matched terms
and the silent per-transmission Telegram message all remain, and the log line
`detection.demoted_out_of_area` records the phrase and the original severity. It only
ever lowers severity, the same shape as the LLM demotion in the detector docstring.

**Chosen on real data.** Whisper wrote the calls as "Victoria Coast Guard radio",
"Victoria Coast Guard" and "Victoria traffic" in all twelve transcripts on the
2026-10-20 copy of the database, so no fuzzy matching was needed. Two of the three
URGENT detections in that copy were Victoria pan-pans and would have been WATCH.

**The judgment call.** A phrase, not the word "Victoria": a vessel named Victoria in
trouble nearby must still ring (there is a test). The cost, stated plainly: a US Coast
Guard call that merely *names* Victoria Coast Guard, for example relaying a local
vessel, is demoted too, and so is a Canadian call about a vessel near the San Juans.
Both stay visible in the silent Telegram stream. If one of those turns out to matter,
the fix is an in-area override from place-name tagging, not removing this rule.

**Revisit when** place-name tagging exists (it can override this for in-area places),
or when the log shows a demoted call that should have rung.

## D35 — Strict urgent gate: only a Coast Guard mayday/pan-pan naming an in-zone place rings

**Decided 2026-11-02**, at the operator's request, while the team troubleshoots other
ways of running the system. **Temporary by intent.** AGENTS.md already accepts missed
detections over false alarms; this pushes that to its limit on purpose.

**The rule** (`[detect] strict_urgent = true`). A CRITICAL or URGENT detection keeps its
severity only if a Coast Guard transmission has all three of (the place may come later, see
the addendum): an **exact** mayday / pan-pan
watchword (`urgent_call_terms`), a Coast Guard speaker phrase (`urgent_speaker_phrases`,
default "coast guard"), and a name from the **in-territory** list (`config/places.toml`,
else `config/places.example.toml`, aliases included). Anything else rates **WATCH**:
console and the silent Telegram stream, no phone ring. It runs after the D34 Victoria
cap, so a Victoria call can never ring. It only ever lowers severity, and every demotion
is logged (`detection.demoted_strict_urgent`) with the reason
(`no_mayday_or_pan_pan`, `not_coast_guard`, `no_in_territory_place`) and any out-of-zone
or edge names found.

**What it knowingly costs.** A vessel's own mayday, a kayaker, a fishing boat, a man
overboard that is not announced as a mayday or pan-pan, and any Coast Guard call that
does not say the place in the same transmission. All of them stay visible in the silent
stream; none ring. The operator accepted this.

**Measured on real data (same-transmission version): it turned every ring off.**
Replayed Tier 1 only over all stored transcripts (Sep 7 to Nov 5), *after* the same
hallucination gate the pipeline applies before detection (426 of 510 transcripts reach
detection; 84 are rejected first): 19 transmissions would have rung under the old rules,
17 with the Victoria rule alone (D34), **0** with a same-transmission gate. Most of the 19
are Coast Guard announcement openers ("Pan-pan x3, all stations, this is Coast Guard
Sector Puget Sound, break"). **Correction (2026-11-05):** the first version of this
paragraph said "17 without the gate, 0 with it" over 422 transcripts. That replay skipped
the hallucination gate, so it counted transcripts the pipeline throws away (Whisper
looping on the Coast Guard's recorded channel 16 notice, repeated words); the old-rules
figure was overstated. **Second correction to an earlier claim:** this decision first said
the location is spoken on channel 22A and so cannot be heard. The data says otherwise:
the location follows the opener within about 30 seconds, on channel 16, as a separate
transmission. The gate was blind to it only because it required everything in one
transmission. That is what the addendum fixes.

**Guards against the gate silently muting everything.** `strict_urgent` with no place
lists raises at startup, as does an alias pointing at an unlisted name; a missing places
file raises (only the default path falls back to the example).

**Known weak spots.** The place match is whole-word anywhere in the transcript, so a
destination ("bound for Friday Harbor") counts; an in-zone name that also exists
elsewhere can ring a call that should not. Both are false alarms, the cheap error.

### D35 addendum 2026-11-02: the place may come in a later transmission (the window)

**Why.** The Coast Guard often opens a pan-pan, says "break", and gives the vessel and
place in its next transmission. Requiring both in one transmission rang nothing.

**How.** A Coast Guard mayday/pan-pan held only for lacking a place becomes an *anchor*
for `strict_window_s` (default 300 s). A later transmission that has a Coast Guard speaker
phrase AND an in-territory place, and is not from an out-of-area station (the Victoria
phrases), completes it: that transmission is stored as a detection with
`tier = "window"` at the anchor's severity, carries the anchor's matched terms, and the
correlator escalates the incident (the opener already opened a WATCH incident, so both
transmissions sit in one record). One escalation per anchor. Clock is the same wall clock
the correlator uses, injectable for tests.

**Two deliberate tightenings of "all three anywhere in five minutes".** (1) The anchor
needs the pan-pan and the Coast Guard phrase in the *same* transmission, and (2) the
completing transmission needs its *own* Coast Guard phrase. Otherwise a vessel's mayday
two minutes before, plus any unrelated boat naming a harbour, would add up to a ring.

**Measured.** Replayed in time order over the same stored transcripts as above, with the
hallucination gate applied first: **4 rings** (old rules 19, Victoria rule alone 17,
same-transmission gate 0). All 4 are real Coast Guard broadcasts: an adrift 24-foot vessel
near the Swinomish Channel railroad bridge, rebroadcast three times (10-30 21:11, 21:27,
21:44), and a green flare near Rosario Strait (10-31 12:46). It took one new alias
("Swinomas Channel"). What it still misses: openers Whisper garbles beyond a pan-pan match
(10-31 13:30), bodies that give only coordinates or a garbled place ("over value street" for
Rosario Strait, 10-31 13:16 and 15:52), and anything where the Coast Guard never says
"Coast Guard". The replay uses the example config's hallucination thresholds, not the
host's own, and no language model (the host runs without one), so it can differ slightly
from live.

**Checked against the live host, 2026-11-05.** Nov 1 to Nov 5 (108 transcripts, 91 reaching
detection): old rules 4 urgent/critical transmissions, new rules 0. The host's own log since
its Nov 2 restart agrees: three `detection.demoted_strict_urgent` lines (two Coast Guard
pan-pan broadcasts about a sailing vessel in distress near Port Townsend, south of the zone,
reason `no_in_territory_place`; one "Pan-pan, securite." fragment, reason `not_coast_guard`),
no rings, no errors, no restarts. The one real distress broadcast in those days was outside
the zone, so no in-zone call has tested the gate yet.

**Known costs.** A repeated rebroadcast more than 5 minutes after the last rings again
(the 21:27 and 21:44 repeats each rang). A cancellation ("false alert", "assistance is no
longer needed") is not understood. A held pan-pan state lives in memory and is lost on
restart, which at worst delays one ring.

**Revisit when** the team is ready to turn the gate off; or to use spoken coordinates
inside the zone (`detect/position.py`, D30) as place evidence, which would catch the two
garbled-name bodies above; or to stop repeats of the same report ringing again.

### D35 addendum 2026-11-21: nobody has to be the Coast Guard (`urgent_speaker_phrases = []`)

**What happened.** On Saturday 2026-11-14 a 41-foot sailboat on fire in Bellingham Bay rang
the gate at 16:20:26 local, via the 5-minute window: a Coast Guard pan-pan opener, held, then
the Coast Guard's own broadcast naming Bellingham Bay 55 seconds later. The crew got there.
But the vessel itself had called "Pan-pan x3, sailing vessel Annabella" at 16:13:49, told the
Coast Guard on channel 16 it had a possible fire and might need assistance, and named
"the south entrance to Squalicum Harbor" at 16:14:45 (an in-zone name) and gave a GPS
position at 16:15:51. The gate held all of that, because a vessel's pan-pan was not a Coast
Guard call, and again the Squalicum Harbor transmission, because it had no Coast Guard
phrase. The first ring was 6 min 37 s after the vessel's pan-pan.

**The change.** An empty `urgent_speaker_phrases` list now means anyone may qualify: a
vessel's own exact mayday/pan-pan is held as an anchor like a Coast Guard one, and a later
transmission naming an in-zone place releases it, whoever spoke. A mayday/pan-pan that names
an in-zone place in the same transmission rings at once. The place is still required, the
Victoria phrases still always block, and the 5-minute window is unchanged. The code default
stays `["coast guard"]`; the example config and the host set `[]`.

**Measured (replay, Tier 1 only, hallucination gate applied, 960 transcripts, Sep 7 to
Nov 21).** Old rules 66 rings, Coast Guard required 12, no speaker requirement **13**. The one
extra ring is Saturday's: at 16:14:45, 5.7 minutes before the alert that actually rang. It
loses none of the 12, and adds no false alarm in 11 weeks. Why so little changes: of 76
detections that contain a mayday/pan-pan term, 61 were Coast Guard, 3 Victoria, and only 12
anything else; 11 of those 12 are junk or chatter (the Coast Guard's recorded notice, "Pan-pan,
securite.", "Mayday, channel 16.", someone saying "mayday, switch to 83 alpha") and none had
an in-zone place within 5 minutes.

**Cost, stated plainly.** A casual or mistaken mayday/pan-pan plus any unrelated boat naming
an in-zone place within 5 minutes now rings. Nothing like that occurred in the data, but
11 weeks is a small sample. The vessel's own call is still never trusted on its own: no place
named, no ring.

**Revisit when** the log shows a ring caused by chatter, or when spoken coordinates inside the
zone (detect/position.py, D30) can release an anchor too: the vessel's GPS position at
16:15:51 was a second, independent release that this rule still cannot use.

## D36 — The web app trusts the station network and Tailscale, never the internet

**Decided 2026-11-21**, with the Marine 1 page (docs/plans/2026-11-21-marine1-web-dashboard.md),
at the operators' choice of "station network plus Tailscale".

**The problem.** The web app trusted only loopback; everyone else needed a share token,
scoped to one incident and minted into an alert link. That fits "open this incident from
the alert", not "anyone in the program opens the page". The page shows recordings of real
people, so the open internet stays ruled out (deploy notes, D26's scope).

**What we did.** `[web] trusted_networks`: a list of source ranges treated like loopback (no
token). Intended contents: Tailscale's 100.64.0.0/10 and the station LAN. Default empty, so
nothing changes until a host lists something. Share tokens still work for everyone else.
The config refuses a malformed entry or a range of size zero ("0.0.0.0/0") at startup.

**The cost, stated plainly.** Anyone on a trusted network can open the page and play the
recordings: every device on the station wifi, and every device on the tailnet. Tailnet
membership becomes the access list, so removing someone means removing them from
Tailscale. The trust is by source address, so it is only as good as those networks: never
port-forward 8080 from the station router, or the internet arrives looking like the LAN.

**Rejected:** a shared password on a public page (forwarded passwords, recordings on the
internet), user accounts (out of scope), a Telegram Mini App (needs a public address anyway).

**Revisit when** the tailnet grows past the people who should hear the traffic, or someone
needs access who cannot run Tailscale.

## D37 — Urgent alerts also go to phones as home-screen web-app notifications

**Decided 2026-11-21**, at the operator's request, to be tested on his iPhone first
(docs/plans/2026-11-21-home-screen-push-alerts.md).

**What.** The Marine 1 page can be added to an iPhone's home screen and, since iOS 16.4,
receive standard Web Push notifications. A new `webpush` alert channel sends urgent and
critical incidents to every phone that turned alerts on, beside Telegram, through the same
router, dedupe and outbox. Health notices are not pushed (D33's reasoning: this sound should
always mean a possible emergency).

**Why not a native app.** Native apps are out of scope for the project, and a Swift app needs
upkeep through every iOS release. Its one real advantage, Apple's Critical Alerts (ringing
through Do Not Disturb), needs Apple's approval. Web push gets the icon and the ring without
the App Store.

**Costs, stated plainly.** One new dependency, `pywebpush` (the standard implementation of
VAPID signing and payload encryption, which must not be hand-written). One new secret
(`VHFWATCH_VAPID_PRIVATE_KEY`, env only). The web app must be reachable over HTTPS, which
Tailscale provides tailnet-only (`tailscale serve`), and that puts the machine name in public
certificate-transparency logs. Like Telegram, it cannot break through Do Not Disturb or Focus,
and it needs the station's internet. A subscription the push service reports gone (404/410)
is deleted and logged.

**Revisit when** the iPhone test shows a problem, when people want Do Not Disturb to be broken
through (that is the native-app question again), or when Android phones join.

### D37 addendum 2026-11-21: the first real test failed on the VAPID contact

The operator's iPhone subscribed correctly, but **Send test alert** failed before anything
reached Apple: `VapidException: Missing 'sub'`. The signing library (`py_vapid`) accepts the
contact only as `mailto:...` or a bare `https://host`; the default was the repository's
GitHub URL, which has a path, and was rejected. Every test had replaced `webpush()` itself,
so none ran that check.

**Fixed:** `vapid_subject` now defaults to empty, meaning this station's own https origin
from `[web] base_url` (`https://vhfwatch.tail89b577.ts.net`), and a set value is validated at
config load, so a bad one stops startup instead of the first alert. A new test runs the real
signing and encryption with only the HTTP POST faked; it fails on the old value. The rule
went into docs/conventions.md §12.

## D38 — A vessel reported unmanned never rings

**Decided 2026-12-04**, at the operator's request, after one night of repeated urgent alerts
for an unmanned vessel in the territory.

**Why.** The Coast Guard broadcasts "received a report of an unmanned and adrift kayak in the
vicinity of Deer Harbor" as a pan-pan and repeats it every ~15 minutes, so the strict gate
(D35) rang on every repeat. There is no one aboard for the fire boat to rescue.

**The rule** (`[detect] unmanned_phrases`). A transcript containing one of these phrases, as
whole words (default "unmanned", "no persons on board", "no person on board", "no one on
board", "nobody on board", "no persons aboard", "no one aboard", "nobody aboard"), is capped
at WATCH: on the console and in the silent Telegram stream, never ringing. Logged as
`detection.demoted_unmanned`. It runs before the strict gate. Under the gate, such a
transcript also releases any held pan-pan (`detection.anchor_dropped_unmanned`), because in
practice it is the body of that very opener; otherwise a later Coast Guard transmission
naming an in-zone place inside the window would still ring it. It is in the code default,
so a host picks it up without editing its config.toml. `[]` turns it off.

**Measured (replay, Tier 1 only, strict gate with `urgent_speaker_phrases = []`, 960
transcripts, Sep 7 to Nov 21).** 16 rings before, **7** after. All 9 removed are unmanned or
"no persons on board" broadcasts: a 24-foot vessel adrift near the Swinomish Channel (3
repeats, 10-30), a blue double kayak off South Beach (3, 11-07), an orange kayak off Deer
Harbor (3, 11-12). All 7 kept are real: a green flare, a disabled sailboat, a kite surfer in
distress, a sailboat on fire. No replay over the nights after Nov 21, which were not copied
off the station.

**Cost, stated plainly.** An unmanned boat or kayak can mean someone is in the water. Those
calls no longer ring; they stay in the silent stream for anyone who looks. It acts only on
what is said: a broadcast that never says "unmanned" (e.g. "disabled sailing vessel, beset by
weather") still rings, and a Whisper misspelling of "unmanned" is not caught. A real distress
call in the same transmission as the word "unmanned" would also be held, which the data has
never shown.

**Revisit when** the team wants person-in-water risk to ring (an exception such as "person in
the water" overriding the cap), or the log shows a missed misspelling worth adding.
