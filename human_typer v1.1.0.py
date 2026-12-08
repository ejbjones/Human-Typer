"""
Human-like auto typer
---------------------
Paste any amount of text, click into a text box, and the script types it
at a human pace, one character at a time, with:
  * a random overall speed (65-125 WPM) picked at startup that then drifts
    only within +/- 7 WPM of that number
  * realistic timing jitter and longer beats after spaces / punctuation
  * occasional typos that get noticed, backspaced, and fixed; before it
    starts you choose the average error rate (%) and how much that rate
    is allowed to vary (+/- %) while typing
  * a ~30 second pause after every few sentences (and a mid-sentence
    pause inside that last sentence)

Setup:   pip install pyautogui
Run:     python human_typer.py
Abort:   slam the mouse into any screen corner (pyautogui failsafe) or Ctrl+C
"""

import random
import re
import sys
import time

import pyautogui

pyautogui.PAUSE = 0          # we control all the timing ourselves
pyautogui.FAILSAFE = True    # mouse to a corner = emergency stop

# ----------------------------- settings ---------------------------------
WPM_MIN = 65                     # startup speed is picked between these
WPM_MAX = 125
WPM_VARIANCE = 7                 # speed then stays within +/- this many WPM
TYPO_BASE_PCT = 4.5              # default average % of letters that get a typo
TYPO_VARIANCE_PCT = 2.0          # default +/- swing of that % while typing
KEEP_TYPO_CHANCE = 0.05          # fraction of typos left uncorrected (5%)
SENTENCES_PER_PAUSE = (3, 5)     # long pause after this many sentences
LONG_PAUSE_SECONDS = 30
START_COUNTDOWN = 8              # seconds to click into your text box
# ------------------------------------------------------------------------

# Speed state. target_wpm is chosen once at startup; current_wpm wanders
# around it but never leaves target_wpm +/- WPM_VARIANCE.
target_wpm = 75
current_wpm = 75

# Error-rate state (in percent). It starts at a random point inside
# base +/- variance and then wanders, never leaving that band.
typo_base_pct = TYPO_BASE_PCT
typo_variance_pct = TYPO_VARIANCE_PCT
current_typo_pct = TYPO_BASE_PCT


def typo_bounds():
    return (max(0.0, typo_base_pct - typo_variance_pct),
            typo_base_pct + typo_variance_pct)


def pick_typo_rate():
    global current_typo_pct
    lo, hi = typo_bounds()
    current_typo_pct = random.uniform(lo, hi)


def drift_typo():
    global current_typo_pct
    lo, hi = typo_bounds()
    step = max(typo_variance_pct, 0.1) * 0.4
    current_typo_pct += random.uniform(-step, step)
    current_typo_pct = max(lo, min(hi, current_typo_pct))


def pick_speed():
    global target_wpm, current_wpm
    target_wpm = random.randint(WPM_MIN, WPM_MAX)
    current_wpm = float(target_wpm)


def drift_speed():
    global current_wpm
    current_wpm += random.uniform(-2.0, 2.0)
    current_wpm = max(target_wpm - WPM_VARIANCE,
                      min(target_wpm + WPM_VARIANCE, current_wpm))


def base_delay():
    # Average seconds per character (1 word = 5 chars). The extra pauses
    # and typo fixes add time, so we shave the base a little.
    return (60.0 / (current_wpm * 5)) * 0.88

KEY_NEIGHBORS = {
    "q": "wa", "w": "qes", "e": "wrd", "r": "etf", "t": "ryg", "y": "tuh",
    "u": "yij", "i": "uok", "o": "ipl", "p": "ol", "a": "qsz", "s": "awdx",
    "d": "sefc", "f": "drgv", "g": "fthb", "h": "gyjn", "j": "hukm",
    "k": "jil", "l": "kop", "z": "asx", "x": "zsc", "c": "xdv", "v": "cfb",
    "b": "vgn", "n": "bhm", "m": "nj",
}

SMART_CHARS = {
    "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
    "\u2013": "-", "\u2014": "-", "\u2026": "...", "\u00a0": " ",
}


def clean_text(text):
    for bad, good in SMART_CHARS.items():
        text = text.replace(bad, good)
    # pyautogui can only type plain keyboard characters
    return "".join(c for c in text if c == "\n" or 32 <= ord(c) < 127)


def press_char(c):
    if c == "\n":
        pyautogui.press("enter")
    else:
        pyautogui.write(c)


def char_delay(c, prev):
    if random.random() < 0.08:
        drift_speed()
    base = base_delay()
    d = max(0.03, random.gauss(base, base * 0.35))
    if c == " ":
        d *= 1.15
    if prev in ",;:":
        d += random.uniform(0.10, 0.30)
    elif prev in ".!?":
        d += random.uniform(0.25, 0.70)
    elif prev == "\n":
        d += random.uniform(0.30, 0.80)
    if random.random() < 0.025:          # tiny "thinking" hesitation
        d += random.uniform(0.35, 1.0)
    return d


def long_pause(reason=""):
    secs = LONG_PAUSE_SECONDS + random.uniform(-2, 4)
    print(f"  ...pausing {secs:.0f}s {reason}")
    time.sleep(secs)


def backspace(n):
    for _ in range(n):
        pyautogui.press("backspace")
        time.sleep(random.uniform(0.05, 0.12))


def make_typo(text, i):
    """Return (wrong_keystrokes, source_chars_consumed, run_on_letters) or None."""
    c = text[i]
    if not c.isalpha():
        return None

    nxt = text[i + 1] if i + 1 < len(text) else ""
    kinds = ["neighbor", "double"]
    if nxt.isalpha():
        kinds += ["swap", "skip"]
    kind = random.choice(kinds)

    # a few more correct letters typed before the mistake gets noticed
    def run_on(start):
        extra = ""
        for ch in text[start:start + random.choice([0, 0, 1, 2, 3])]:
            if not ch.isalpha():
                break
            extra += ch
        return extra

    if kind == "neighbor":
        options = KEY_NEIGHBORS.get(c.lower())
        if not options:
            return None
        wrong = random.choice(options)
        wrong = wrong.upper() if c.isupper() else wrong
        return wrong, 1, run_on(i + 1)
    if kind == "double":
        return c + c, 1, run_on(i + 1)        # accidental double tap
    if kind == "swap":
        return nxt + c, 2, run_on(i + 2)      # letters out of order
    if kind == "skip":
        return "", 1, (run_on(i + 1) or nxt)  # forgot a letter entirely
    return None


def type_sentence(s, mid_pause_at=None):
    prev = ""
    i = 0
    just_fixed = False
    while i < len(s):
        c = s[i]

        if mid_pause_at is not None and i == mid_pause_at:
            long_pause("(mid-sentence)")
            mid_pause_at = None

        if random.random() < 0.03:
            drift_typo()

        if not just_fixed and random.random() < current_typo_pct / 100.0:
            typo = make_typo(s, i)
            if typo:
                core, consumed, extra = typo

                if random.random() < KEEP_TYPO_CHANCE:
                    # leave this one in: type the mistake and move on
                    for ch in core:
                        press_char(ch)
                        time.sleep(char_delay(ch, prev))
                        prev = ch
                    i += consumed
                    continue

                wrong = core + extra
                for ch in wrong:
                    press_char(ch)
                    time.sleep(char_delay(ch, prev))
                    prev = ch
                time.sleep(random.uniform(0.30, 0.90))   # "oh, wait..."
                backspace(len(wrong))
                time.sleep(random.uniform(0.10, 0.30))
                just_fixed = True        # retype correctly, no nested typo
                prev = ""
                continue                 # resume at same index

        just_fixed = False
        press_char(c)
        time.sleep(char_delay(c, prev))
        prev = c
        i += 1


def split_sentences(text):
    parts = re.findall(r'.+?(?:[.!?]+["\')\]]*(?:\s+|$)|$)', text, flags=re.S)
    return [p for p in parts if p]


def human_type(text):
    sentences = split_sentences(text)
    pause_every = random.randint(*SENTENCES_PER_PAUSE)
    count = 0

    for idx, sentence in enumerate(sentences):
        count += 1
        is_last_of_group = count >= pause_every

        mid = None
        if is_last_of_group:
            spaces = [m.start() for m in re.finditer(" ", sentence.strip())]
            if len(spaces) >= 4:
                mid = random.choice(spaces[1:-1]) + 1

        type_sentence(sentence, mid_pause_at=mid)

        if is_last_of_group and idx != len(sentences) - 1:
            long_pause("(end of group)")
            count = 0
            pause_every = random.randint(*SENTENCES_PER_PAUSE)


def read_input():
    print("Paste or type the text you want typed.")
    print("When finished, type END on its own line and press Enter.\n")
    lines = []
    while True:
        try:
            line = input()
        except EOFError:
            break
        if line.strip() == "END":
            break
        lines.append(line)
    return "\n".join(lines).strip()


def ask_float(prompt, default, lo, hi):
    while True:
        raw = input(f"{prompt} [{default}]: ").strip()
        if not raw:
            return default
        try:
            val = float(raw.rstrip("%"))
        except ValueError:
            print("  Please enter a number.")
            continue
        if lo <= val <= hi:
            return val
        print(f"  Please enter a value between {lo} and {hi}.")


def configure_errors():
    global typo_base_pct, typo_variance_pct
    print("\nError settings (press Enter to keep the default):")
    typo_base_pct = ask_float(
        "  Average error rate, % of letters mistyped (0-30)",
        TYPO_BASE_PCT, 0, 30)
    typo_variance_pct = ask_float(
        "  Error-rate variability, +/- % (0 = constant rate)",
        TYPO_VARIANCE_PCT, 0, 30)
    pick_typo_rate()
    lo, hi = typo_bounds()
    print(f"  -> error rate will wander between {lo:.1f}% and {hi:.1f}%")


def main():
    text = clean_text(read_input())
    if not text:
        print("No text entered. Exiting.")
        sys.exit(0)

    configure_errors()
    pick_speed()
    words = len(text.split())
    est_min = words / target_wpm
    print(f"\n{words} words. Picked speed: ~{target_wpm} WPM "
          f"(will stay within {target_wpm - WPM_VARIANCE}-{target_wpm + WPM_VARIANCE}).")
    print(f"Estimated time (before long pauses): ~{est_min:.1f} min.")
    print(f"Click into your text box now. Starting in {START_COUNTDOWN} seconds...")
    print("(Move the mouse into a screen corner to abort.)\n")

    for n in range(START_COUNTDOWN, 0, -1):
        print(f"  {n}...", end="\r", flush=True)
        time.sleep(1)
    print("  Typing!    ")

    try:
        human_type(text)
        print("\nDone.")
    except pyautogui.FailSafeException:
        print("\nAborted (failsafe triggered).")
    except KeyboardInterrupt:
        print("\nStopped by user.")


if __name__ == "__main__":
    main()
