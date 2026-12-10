"""Studio Pro Stereo 48kHz Creator SFX Engine for HV Studio.

Generates 24 studio-mastered, warm, stereo 48kHz WAV sound effects (whooshes, zoom swooshes,
modern creator pops, iOS-style notification chimes, tactile toggle clicks, warm phone-audible sub impacts,
DSLR shutters, shimmer reveals) with:
- Sculpted pink/brown noise + time-varying resonant SVF bandpass filtering (zero white-noise harshness)
- Warm analog harmonic saturation (audible even on smartphone speakers)
- True stereo spatial sweeps + subtle velvet early-reflection room ambience
- Clean -1.5 dBFS peak mastering & zero dead leading/trailing silence.
"""
import math
import wave
from pathlib import Path

import numpy as np

SR = 48000
PACK_DIR = Path(__file__).resolve().parent / "assets" / "pro_sfx"

# Metadata shown directly in Studio Pro SFX tab (Vietnamese friendly titles + groups)
PRO_SFX_META = {
    "pro_whoosh_silk_fast": ("Vuốt lụa nhanh (Whip Pan)", "transition", True),
    "pro_whoosh_deep_air": ("Gió trầm điện ảnh", "transition", True),
    "pro_whoosh_zoom_in": ("Swoosh Zoom Vào (Punch-In)", "transition", True),
    "pro_whoosh_zoom_out": ("Swoosh Zoom Ra (Zoom-Out)", "transition", True),
    "pro_whoosh_swish_soft": ("Lướt thẻ nhẹ (Card Slide)", "motion", True),
    "pro_riser_cinematic": ("Riser tăng kịch tính", "tension", True),
    "pro_pop_bubble_soft": ("Pop bong bóng mượt (CapCut)", "text", True),
    "pro_pop_glass_clean": ("Pop kính trong (Graphic)", "text", True),
    "pro_notif_chime": ("Chuông thông báo (iOS/IG)", "alert", True),
    "pro_toggle_on": ("Gạt công tắc BẬT", "click", True),
    "pro_toggle_off": ("Gạt công tắc TẮT", "click", False),
    "pro_tick_counter": ("Tích nhảy số (Counter)", "click", False),
    "pro_key_type_soft": ("Gõ phím êm", "text", False),
    "pro_confirm_spark": ("Xác nhận tinh tế", "reveal", True),
    "pro_thump_warm": ("Thump trầm ấm (Hook/Zoom)", "impact", True),
    "pro_boom_cinema": ("Boom điện ảnh stereo", "impact", True),
    "pro_sub_drop_clean": ("Sub Drop sạch", "impact", True),
    "pro_hit_crisp": ("Cú cắt sắc gọn (Cut Hit)", "impact", True),
    "pro_reveal_shimmer": ("Lấp lánh ấm (Product Reveal)", "reveal", True),
    "pro_camera_shutter": ("Màn trập máy ảnh DSLR", "foley", True),
    "pro_flash_swell": ("Chớp sáng Flash", "foley", True),
    "pro_page_flip": ("Lật trang / trượt ảnh", "foley", False),
    "pro_pencil_underline": ("Gạch chân chú thích", "foley", False),
    "pro_ding_clean": ("Ding 5 sao trong trẻo", "reveal", True),
    "pro_cash_ching": ("Tiền về Cha-Ching (Tiết kiệm)", "reveal", True),
    "pro_money_loss": ("Mất tiền / Trừ tài khoản (Drop)", "alert", True),
    "pro_alert_ping": ("Cảnh báo đỏ / Pattern Interrupt", "alert", True),
    "pro_imessage_pop": ("Tin nhắn iMessage / DM bật lên", "text", True),
}


def _rng(seed):
    return np.random.default_rng(seed)


def _pink_noise(n, seed):
    """Voss-McCartney / FFT-shaped silky pink noise (1/f spectrum, warm & organic)."""
    white = _rng(seed).standard_normal(n)
    spec = np.fft.rfft(white)
    freqs = np.fft.rfftfreq(n, 1.0 / SR)
    scale = 1.0 / np.maximum(freqs, 20.0) ** 0.55
    scale[0] = 0.0
    out = np.fft.irfft(spec * scale, n=n)
    return out / (np.max(np.abs(out)) + 1e-9)


def _svf_sweep(x, fc_arr, q=1.5, mode="bp"):
    """Time-varying Chamberlin State-Variable Filter (smooth resonant sweep with zero zipper noise)."""
    n = len(x)
    out = np.empty(n, dtype=np.float64)
    lp = bp = 0.0
    inv_q = 1.0 / max(0.5, float(q))
    two_pi_sr = 2.0 * math.pi / SR
    for i in range(n):
        f = min(0.85, 2.0 * math.sin(min(0.45, fc_arr[i] * two_pi_sr * 0.5)))
        hp = x[i] - lp - inv_q * bp
        bp += f * hp
        lp += f * bp
        if mode == "bp":
            out[i] = bp
        elif mode == "lp":
            out[i] = lp
        else:
            out[i] = hp
    return out


def _lp1(x, cutoff):
    """Smooth one-pole lowpass filter."""
    rc = 1.0 / (2.0 * math.pi * max(20.0, cutoff))
    a = (1.0 / SR) / (rc + 1.0 / SR)
    out = np.empty_like(x)
    y = 0.0
    for i in range(len(x)):
        y += a * (x[i] - y)
        out[i] = y
    return out


def _hp1(x, cutoff):
    """Smooth one-pole highpass filter."""
    return x - _lp1(x, cutoff)


def _velvet_room(L, R, wet=0.18, decay_ms=140.0):
    """Subtle studio early-reflection stereo ambience so SFX sit naturally in real space."""
    extra = int(SR * (decay_ms / 1000.0) * 1.4)
    n = len(L) + extra
    oL = np.zeros(n, dtype=np.float64)
    oR = np.zeros(n, dtype=np.float64)
    oL[:len(L)] = L
    oR[:len(R)] = R
    wL = np.zeros(n, dtype=np.float64)
    wR = np.zeros(n, dtype=np.float64)
    # Prime-spaced early reflection taps (in ms) with stereo cross-feed
    taps_L = [(7.3, 0.42), (16.7, -0.34), (29.1, 0.27), (47.9, -0.20), (71.3, 0.14), (103.0, -0.09)]
    taps_R = [(9.1, -0.40), (19.3, 0.33), (33.7, -0.25), (53.1, 0.19), (79.7, -0.13), (112.0, 0.08)]
    for ms, g in taps_L:
        d = int(SR * ms / 1000.0)
        if d < n:
            end = min(n, d + len(L))
            span = end - d
            wL[d:end] += (L[:span] * 0.7 + R[:span] * 0.3) * g
    for ms, g in taps_R:
        d = int(SR * ms / 1000.0)
        if d < n:
            end = min(n, d + len(L))
            span = end - d
            wR[d:end] += (R[:span] * 0.7 + L[:span] * 0.3) * g
    wL = _lp1(wL, 4200.0)
    wR = _lp1(wR, 4200.0)
    return oL + wL * wet, oR + wR * wet


def _master_stereo(L, R, peak_db=-1.5, sat=1.15, trim_tail=True):
    """Analog soft-clip warmth + DC block + gentle air rolloff + true-peak normalization."""
    L = _hp1(L, 28.0)
    R = _hp1(R, 28.0)
    L = np.tanh(L * sat) / math.tanh(sat)
    R = np.tanh(R * sat) / math.tanh(sat)
    # Gentle fade edges (zero clicks)
    f_in = min(len(L) // 10, int(SR * 0.0025))
    f_out = min(len(L) // 4, int(SR * 0.015))
    if f_in > 1:
        ramp = np.linspace(0.0, 1.0, f_in)
        L[:f_in] *= ramp
        R[:f_in] *= ramp
    if f_out > 1:
        ramp = np.linspace(1.0, 0.0, f_out)
        L[-f_out:] *= ramp
        R[-f_out:] *= ramp
    peak = max(float(np.max(np.abs(L))), float(np.max(np.abs(R))), 1e-9)
    target = 10.0 ** (peak_db / 20.0)
    L *= target / peak
    R *= target / peak
    if trim_tail:
        env = np.maximum(np.abs(L), np.abs(R))
        active = np.where(env > 0.0025)[0]
        if len(active):
            end = min(len(L), int(active[-1]) + int(SR * 0.025))
            L, R = L[:end], R[:end]
            fo = min(len(L), int(SR * 0.015))
            if fo > 1:
                L[-fo:] *= np.linspace(1.0, 0.0, fo)
                R[-fo:] *= np.linspace(1.0, 0.0, fo)
    return L, R


def _write_wav(path, L, R):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    inter = np.empty(len(L) * 2, dtype=np.int16)
    inter[0::2] = np.clip(L * 32767.0, -32768, 32767).astype(np.int16)
    inter[1::2] = np.clip(R * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(inter.tobytes())


def _make_whoosh(dur, f_lo, f_hi, f_end, sub_hz, pan_dir, seed, q=1.55, wet=0.20, peak_pos=0.45):
    n = int(SR * dur)
    t = np.linspace(0.0, 1.0, n)
    # Asymmetric organic breath envelope
    u_in = np.clip(t / max(1e-6, peak_pos), 0.0, 1.0)
    u_out = np.clip((t - peak_pos) / max(1e-6, 1.0 - peak_pos), 0.0, 1.0)
    env = np.where(t < peak_pos, np.sin(0.5 * math.pi * u_in) ** 1.7,
                   np.cos(0.5 * math.pi * u_out) ** 2.2)
    fc = np.where(t < peak_pos,
                  f_lo + (f_hi - f_lo) * (t / peak_pos) ** 1.4,
                  f_end + (f_hi - f_end) * (1.0 - (t - peak_pos) / max(1e-6, 1.0 - peak_pos)) ** 1.8)
    nL = _pink_noise(n, seed)
    nR = _pink_noise(n, seed + 101)
    airL = _svf_sweep(nL, fc, q=q, mode="bp") * env
    airR = _svf_sweep(nR, fc * 1.03, q=q, mode="bp") * env
    # Subtle warm chest body (sub air thump)
    if sub_hz > 0:
        ph = 2.0 * math.pi * np.cumsum(sub_hz * (1.25 - 0.55 * t) / SR)
        body = np.sin(ph) * (env ** 1.35) * 0.42
        airL += body
        airR += body
    # Smooth stereo pan motion (left->right or center->wide)
    pan = 0.5 + pan_dir * 0.28 * (t - 0.5)
    L = airL * np.cos(pan * math.pi * 0.5) * 1.4
    R = airR * np.sin(pan * math.pi * 0.5) * 1.4
    L, R = _velvet_room(L, R, wet=wet, decay_ms=110.0)
    return _master_stereo(L, R, peak_db=-1.8, sat=1.22)


def _make_pop(dur, f0, f1, harm_mix, click_amt, seed, wet=0.14):
    n = int(SR * dur)
    t = np.arange(n) / SR
    # Exponential bubble pitch rise
    tau = dur * 0.26
    freq = f1 - (f1 - f0) * np.exp(-t / max(0.005, tau))
    ph = 2.0 * math.pi * np.cumsum(freq / SR)
    env = (1.0 - np.exp(-t / 0.0025)) * np.exp(-t / (dur * 0.24))
    tone = (np.sin(ph) + harm_mix * np.sin(2.0 * ph + 0.3) + harm_mix * 0.35 * np.sin(3.0 * ph)) * env
    # Organic muted woody click transient
    clk_n = _svf_sweep(_pink_noise(n, seed), np.full(n, f1 * 2.2), q=1.8, mode="bp")
    clk = clk_n * np.exp(-t / 0.0055) * click_amt
    sig = tone + clk
    # Subtle stereo width (0.16ms micro-Haas + velvet room: zero comb/phase hollowness)
    d = max(1, int(SR * 0.00016))
    L = sig.copy()
    R = np.concatenate([np.zeros(d), sig[:-d]]) * 0.96 + sig * 0.04
    L, R = _velvet_room(L, R, wet=wet, decay_ms=90.0)
    return _master_stereo(L, R, peak_db=-2.0, sat=1.18)


def _make_chime(notes, dur, warmth=0.35, wet=0.26):
    """Warm Rhodes/Glass harmonic bell chime (iOS / Apple Creator aesthetic)."""
    n = int(SR * dur)
    t = np.arange(n) / SR
    L = np.zeros(n, dtype=np.float64)
    R = np.zeros(n, dtype=np.float64)
    for idx, (start_s, hz, amp, decay) in enumerate(notes):
        s0 = int(start_s * SR)
        if s0 >= n:
            continue
        lt = t[:n - s0]
        attack = 1.0 - np.exp(-lt / 0.0035)
        body = (
            np.sin(2.0 * math.pi * hz * lt) * np.exp(-lt / decay)
            + warmth * np.sin(2.0 * math.pi * hz * 2.0 * lt) * np.exp(-lt / (decay * 0.45))
            + 0.14 * np.sin(2.0 * math.pi * hz * 3.005 * lt) * np.exp(-lt / (decay * 0.20))
        ) * attack * amp
        pan = 0.42 if idx % 2 == 0 else 0.58
        L[s0:] += body * math.cos(pan * math.pi * 0.5) * 1.4
        R[s0:] += body * math.sin(pan * math.pi * 0.5) * 1.4
    L, R = _velvet_room(L, R, wet=wet, decay_ms=170.0)
    return _master_stereo(L, R, peak_db=-2.2, sat=1.10)


def _make_toggle(up=True, seed=31):
    """Physical tactile iOS-style switch click (tiny mechanical snap + warm pitched thock)."""
    dur = 0.095
    n = int(SR * dur)
    t = np.arange(n) / SR
    f_start, f_end = (420.0, 920.0) if up else (780.0, 340.0)
    freq = f_end + (f_start - f_end) * np.exp(-t / 0.012)
    ph = 2.0 * math.pi * np.cumsum(freq / SR)
    thock = np.sin(ph) * (1.0 - np.exp(-t / 0.0012)) * np.exp(-t / 0.014) * 0.85
    snap = _svf_sweep(_pink_noise(n, seed), np.full(n, 3200.0 if up else 2200.0), q=1.3, mode="bp") * np.exp(-t / 0.0035) * 0.9
    sig = thock + snap
    L, R = _velvet_room(sig, sig * 0.97, wet=0.10, decay_ms=55.0)
    return _master_stereo(L, R, peak_db=-2.5, sat=1.15)


def _make_impact(dur, f_hi, f_lo, decay, punch_amt, seed, wet=0.28):
    """Phone-audible warm sub-bass impact (fundamental + warm saturated 2nd/3rd harmonics + crisp chest attack)."""
    n = int(SR * dur)
    t = np.arange(n) / SR
    freq = f_lo + (f_hi - f_lo) * np.exp(-t / (decay * 0.22))
    ph = 2.0 * math.pi * np.cumsum(freq / SR)
    env = (1.0 - np.exp(-t / 0.003)) * np.exp(-t / decay)
    sub = (np.sin(ph) + 0.34 * np.sin(2.0 * ph) + 0.12 * np.sin(3.0 * ph)) * env
    # Crisp air/wood transient at impact point
    tr = _svf_sweep(_pink_noise(n, seed), np.linspace(1400.0, 180.0, n), q=1.1, mode="bp") * np.exp(-t / 0.032) * punch_amt
    # Stereo wide low-mid bloom
    trR = _svf_sweep(_pink_noise(n, seed + 55), np.linspace(1350.0, 175.0, n), q=1.1, mode="bp") * np.exp(-t / 0.034) * punch_amt
    L = sub + tr
    R = sub + trR
    L, R = _velvet_room(L, R, wet=wet, decay_ms=210.0)
    return _master_stereo(L, R, peak_db=-1.2, sat=1.45)


def _make_camera_shutter(seed=77):
    """Realistic 2-curtain mechanical DSLR shutter click."""
    dur = 0.22
    n = int(SR * dur)
    t = np.arange(n) / SR
    noise1 = _pink_noise(n, seed)
    noise2 = _pink_noise(n, seed + 9)
    # Front curtain (0ms) + Rear curtain (56ms)
    c1_env = np.exp(-t / 0.008)
    t2 = np.maximum(0.0, t - 0.056)
    c2_env = np.where(t >= 0.056, np.exp(-t2 / 0.011) * 0.85, 0.0)
    body1 = _svf_sweep(noise1, np.full(n, 2400.0), q=1.1, mode="bp") * c1_env
    body2 = _svf_sweep(noise2, np.full(n, 1850.0), q=1.2, mode="bp") * c2_env
    mech = (np.sin(2.0 * math.pi * 680.0 * t) * np.exp(-t / 0.006) * 0.45
            + np.where(t >= 0.056, np.sin(2.0 * math.pi * 520.0 * t2) * np.exp(-t2 / 0.008) * 0.35, 0.0))
    L = body1 + body2 * 0.92 + mech
    R = body1 * 0.94 + body2 + mech
    L, R = _velvet_room(L, R, wet=0.14, decay_ms=70.0)
    return _master_stereo(L, R, peak_db=-1.6, sat=1.25)


def _make_shimmer(dur=0.95):
    """Velvety stereo harmonic shimmer swell (warm major-9th chord, zero harshness)."""
    n = int(SR * dur)
    t = np.arange(n) / SR
    env = np.sin(math.pi * np.clip(t / dur, 0.0, 1.0)) ** 1.4
    freqs = [523.25, 659.25, 783.99, 987.77, 1174.66, 1567.98]
    L = np.zeros(n, dtype=np.float64)
    R = np.zeros(n, dtype=np.float64)
    for i, hz in enumerate(freqs):
        stagger = i * 0.045
        lt = np.maximum(0.0, t - stagger)
        e = np.where(t >= stagger, (1.0 - np.exp(-lt / 0.08)) * np.exp(-lt / (dur * 0.42)), 0.0)
        vib = 1.0 + 0.003 * np.sin(2.0 * math.pi * (4.5 + i * 0.4) * t)
        sig = np.sin(2.0 * math.pi * hz * lt * vib) * e * (0.45 / (1 + i * 0.25))
        pan = 0.25 + 0.50 * (i / max(1, len(freqs) - 1))
        L += sig * math.cos(pan * math.pi * 0.5)
        R += sig * math.sin(pan * math.pi * 0.5)
    air = _svf_sweep(_pink_noise(n, 88), np.linspace(1800.0, 5200.0, n), q=1.2, mode="bp") * env * 0.14
    L, R = _velvet_room(L + air, R + air * 0.95, wet=0.30, decay_ms=220.0)
    return _master_stereo(L, R, peak_db=-3.0, sat=1.08)


def _make_riser(dur=1.15, seed=91):
    """Smooth tension riser swelling up cleanly to the cut."""
    n = int(SR * dur)
    t = np.linspace(0.0, 1.0, n)
    env = (t ** 2.1) * np.where(t > 0.94, (1.0 - t) / 0.06, 1.0)
    fc = 160.0 * (22.0 ** t)   # exponential sweep 160Hz -> 3520Hz
    nL = _svf_sweep(_pink_noise(n, seed), fc, q=2.2, mode="bp") * env
    nR = _svf_sweep(_pink_noise(n, seed + 13), fc * 1.04, q=2.2, mode="bp") * env
    ph = 2.0 * math.pi * np.cumsum((75.0 + 185.0 * (t ** 2.0)) / SR)
    sub = np.sin(ph) * env * 0.35
    L, R = _velvet_room(nL + sub, nR + sub, wet=0.22, decay_ms=140.0)
    return _master_stereo(L, R, peak_db=-2.0, sat=1.25)


def _make_paper_or_pencil(dur, f_lo, f_hi, seed):
    n = int(SR * dur)
    t = np.linspace(0.0, 1.0, n)
    env = np.sin(math.pi * t) ** 1.3
    fc = f_lo + (f_hi - f_lo) * t
    nL = _svf_sweep(_pink_noise(n, seed), fc, q=1.4, mode="bp") * env
    nR = _svf_sweep(_pink_noise(n, seed + 7), fc * 1.06, q=1.4, mode="bp") * env
    L, R = _velvet_room(nL, nR, wet=0.14, decay_ms=80.0)
    return _master_stereo(L, R, peak_db=-3.0, sat=1.12)


def _make_cash_ching(seed=61):
    """Crisp modern Cha-Ching: mechanical drawer flick + bright sparkling stereo coins/bell."""
    dur = 0.75
    n = int(SR * dur)
    t = np.arange(n) / SR
    # Mechanical latch flick at 0..45ms
    latch = _svf_sweep(_pink_noise(n, seed), np.linspace(2600.0, 4200.0, n), q=1.5, mode="bp") * np.exp(-t / 0.016) * 0.55
    # Bright bell harmonics starting at 42ms (E6 + B6 + E7 shimmer)
    L = latch.copy()
    R = latch * 0.94
    bell_notes = [(0.038, 1318.5, 0.75, 0.26), (0.046, 1975.5, 0.85, 0.30), (0.062, 2637.0, 0.65, 0.36), (0.095, 3135.9, 0.38, 0.28)]
    for idx, (s_s, hz, amp, dec) in enumerate(bell_notes):
        s0 = int(s_s * SR)
        lt = t[:n - s0]
        sig = (np.sin(2.0 * math.pi * hz * lt) + 0.28 * np.sin(2.0 * math.pi * hz * 2.01 * lt)) * (1.0 - np.exp(-lt / 0.002)) * np.exp(-lt / dec) * amp
        pan = 0.35 if idx % 2 == 0 else 0.65
        L[s0:] += sig * math.cos(pan * math.pi * 0.5) * 1.4
        R[s0:] += sig * math.sin(pan * math.pi * 0.5) * 1.4
    L, R = _velvet_room(L, R, wet=0.26, decay_ms=170.0)
    return _master_stereo(L, R, peak_db=-1.6, sat=1.15)


def _make_money_loss(seed=62):
    """Painful bank-deduction sound: downward minor-third double tone + deep muted sub-thud."""
    dur = 0.58
    n = int(SR * dur)
    t = np.arange(n) / SR
    L = np.zeros(n, dtype=np.float64)
    R = np.zeros(n, dtype=np.float64)
    # Two descending muted Rhodes tones (F5 -> D5 -> B4 gravity feel)
    for idx, (s_s, f0, f1, dec) in enumerate([(0.0, 587.3, 523.25, 0.14), (0.11, 440.0, 349.2, 0.26)]):
        s0 = int(s_s * SR)
        lt = t[:n - s0]
        freq = f1 + (f0 - f1) * np.exp(-lt / 0.045)
        ph = 2.0 * math.pi * np.cumsum(freq / SR)
        sig = (np.sin(ph) + 0.28 * np.sin(2.0 * ph)) * (1.0 - np.exp(-lt / 0.003)) * np.exp(-lt / dec) * 0.72
        pan = 0.45 if idx == 0 else 0.55
        L[s0:] += sig * math.cos(pan * math.pi * 0.5) * 1.35
        R[s0:] += sig * math.sin(pan * math.pi * 0.5) * 1.35
    # Deep chest thud at the drop
    sub_ph = 2.0 * math.pi * np.cumsum((120.0 * np.exp(-t / 0.09) + 46.0) / SR)
    sub = np.sin(sub_ph) * np.exp(-t / 0.18) * 0.55
    L, R = _velvet_room(L + sub, R + sub, wet=0.22, decay_ms=150.0)
    return _master_stereo(L, R, peak_db=-1.5, sat=1.30)


def _make_alert_ping(seed=63):
    """Crisp urgent attention alert (double-pulse modern UI warning, never harsh siren)."""
    dur = 0.46
    n = int(SR * dur)
    t = np.arange(n) / SR
    L = np.zeros(n, dtype=np.float64)
    R = np.zeros(n, dtype=np.float64)
    for s_s, hz, dec in ((0.0, 987.77, 0.09), (0.125, 987.77, 0.19)):
        s0 = int(s_s * SR)
        lt = t[:n - s0]
        sig = (np.sin(2.0 * math.pi * hz * lt) + 0.35 * np.sin(2.0 * math.pi * hz * 1.5 * lt)) * (1.0 - np.exp(-lt / 0.002)) * np.exp(-lt / dec) * 0.85
        L[s0:] += sig
        R[s0:] += sig * 0.96
    th = np.sin(2.0 * math.pi * 140.0 * t) * np.exp(-t / 0.04) * 0.45
    L, R = _velvet_room(L + th, R + th, wet=0.20, decay_ms=110.0)
    return _master_stereo(L, R, peak_db=-1.8, sat=1.22)


def generate_pack(target_dir=None, overwrite=False):
    """Generate all 24 Studio Pro stereo 48kHz WAV files into target_dir (default: app/assets/pro_sfx)."""
    out = Path(target_dir or PACK_DIR)
    out.mkdir(parents=True, exist_ok=True)
    builders = {
        "pro_whoosh_silk_fast": lambda: _make_whoosh(0.28, 260, 2100, 320, 95, 1.0, 11, q=1.45, wet=0.18, peak_pos=0.44),
        "pro_whoosh_deep_air": lambda: _make_whoosh(0.46, 140, 1150, 180, 68, -1.0, 12, q=1.65, wet=0.24, peak_pos=0.46),
        "pro_whoosh_zoom_in": lambda: _make_whoosh(0.32, 220, 2400, 900, 88, 0.7, 13, q=1.60, wet=0.18, peak_pos=0.62),
        "pro_whoosh_zoom_out": lambda: _make_whoosh(0.34, 1900, 900, 180, 74, -0.7, 14, q=1.55, wet=0.18, peak_pos=0.30),
        "pro_whoosh_swish_soft": lambda: _make_whoosh(0.20, 420, 2600, 620, 0, 0.8, 15, q=1.35, wet=0.15, peak_pos=0.42),
        "pro_riser_cinematic": lambda: _make_riser(1.10, 16),
        "pro_pop_bubble_soft": lambda: _make_pop(0.14, 210, 680, 0.22, 0.25, 21, wet=0.14),
        "pro_pop_glass_clean": lambda: _make_pop(0.16, 480, 1320, 0.35, 0.30, 22, wet=0.18),
        "pro_notif_chime": lambda: _make_chime([(0.0, 880.0, 0.85, 0.16), (0.075, 1318.5, 1.0, 0.28)], 0.52, warmth=0.30, wet=0.26),
        "pro_toggle_on": lambda: _make_toggle(True, 31),
        "pro_toggle_off": lambda: _make_toggle(False, 32),
        "pro_tick_counter": lambda: _make_pop(0.045, 950, 1850, 0.18, 0.40, 33, wet=0.06),
        "pro_key_type_soft": lambda: _make_pop(0.055, 620, 1250, 0.15, 0.55, 34, wet=0.08),
        "pro_confirm_spark": lambda: _make_chime([(0.0, 659.25, 0.75, 0.15), (0.065, 987.77, 0.85, 0.20), (0.13, 1318.5, 1.0, 0.32)], 0.58, warmth=0.25, wet=0.26),
        "pro_thump_warm": lambda: _make_impact(0.38, 165, 52, 0.13, 0.55, 41, wet=0.22),
        "pro_boom_cinema": lambda: _make_impact(1.15, 130, 38, 0.42, 0.70, 42, wet=0.34),
        "pro_sub_drop_clean": lambda: _make_impact(0.82, 105, 34, 0.32, 0.20, 43, wet=0.22),
        "pro_hit_crisp": lambda: _make_impact(0.28, 220, 62, 0.085, 0.90, 44, wet=0.20),
        "pro_reveal_shimmer": lambda: _make_shimmer(0.95),
        "pro_camera_shutter": lambda: _make_camera_shutter(51),
        "pro_flash_swell": lambda: _make_whoosh(0.40, 900, 3800, 420, 110, 0.4, 52, q=1.15, wet=0.28, peak_pos=0.22),
        "pro_page_flip": lambda: _make_paper_or_pencil(0.24, 900, 3200, 53),
        "pro_pencil_underline": lambda: _make_paper_or_pencil(0.28, 1600, 2900, 54),
        "pro_ding_clean": lambda: _make_chime([(0.0, 1174.66, 1.0, 0.34)], 0.55, warmth=0.28, wet=0.28),
        "pro_cash_ching": lambda: _make_cash_ching(61),
        "pro_money_loss": lambda: _make_money_loss(62),
        "pro_alert_ping": lambda: _make_alert_ping(63),
        "pro_imessage_pop": lambda: _make_pop(0.15, 340, 1080, 0.25, 0.22, 64, wet=0.16),
    }
    created = []
    for stem, fn in builders.items():
        fp = out / f"{stem}.wav"
        if overwrite or not fp.is_file() or fp.stat().st_size < 1000:
            L, R = fn()
            _write_wav(fp, L, R)
            created.append(str(fp))
    return created


def ensure_pack():
    """Ensure the bundled Studio Pro SFX pack exists (runs once, instant when already built)."""
    if not PACK_DIR.is_dir() or len(list(PACK_DIR.glob("pro_*.wav"))) < len(PRO_SFX_META):
        generate_pack(PACK_DIR, overwrite=False)
    return PACK_DIR


def path_for(stem):
    """Return absolute path to a Studio Pro SFX WAV by stem name."""
    ensure_pack()
    fp = PACK_DIR / f"{stem}.wav"
    return fp if fp.is_file() else None


if __name__ == "__main__":
    made = generate_pack(overwrite=True)
    print(f"Generated {len(made)} Studio Pro SFX in {PACK_DIR}")
