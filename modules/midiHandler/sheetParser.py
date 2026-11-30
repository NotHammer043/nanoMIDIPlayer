import os
import re
import mido

# Standard 61-key Virtual Piano / PlayPianoSheets layout (MIDI notes 36 to 96)
VIRTUAL_PIANO_SCALE = "1!2@34$5%6^78*9(0qQwWeErtTyYuiIoOpPasSdDfgGhHjJklLzZxcCvVbBnm"
CHAR_TO_MIDI = {ch: 36 + idx for idx, ch in enumerate(VIRTUAL_PIANO_SCALE)}

_BPM_PATTERN = re.compile(r"(?:bpm|tempo)\s*[:=]\s*(\d{2,3})", re.IGNORECASE)


def detect_bpm(text: str, default_bpm: int = 120) -> int:
    match = _BPM_PATTERN.search(text)
    if match:
        bpm = int(match.group(1))
        if 30 <= bpm <= 300:
            return bpm
    return default_bpm


def parse_qwerty_sheet(text: str):
    """
    Parse a Virtual Piano / PlayPianoSheets QWERTY text sheet into a sequence of events.
    Returns a list of tuples: (notes_list, step_units)
      - notes_list: list[int] of MIDI note numbers (empty list means a rest/pause)
      - step_units: float duration in "steps" (1.0 = one eighth-note step)
    """
    events = []
    lines = text.splitlines()

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            if events:
                events.append(([], 1.0))
            continue

        # Skip comment or metadata header lines (e.g. "// Chorus", "# Intro", "BPM: 120")
        if line.startswith("//") or line.startswith("#") or _BPM_PATTERN.match(line):
            continue

        i = 0
        n = len(line)
        while i < n:
            ch = line[i]

            # Chord in brackets [...] or (...)
            if ch in ("[", "("):
                close_ch = "]" if ch == "[" else ")"
                end_idx = line.find(close_ch, i + 1)
                if end_idx != -1:
                    chord_str = line[i + 1 : end_idx]
                    chord_notes = []
                    for c in chord_str:
                        note = CHAR_TO_MIDI.get(c)
                        if note is not None and note not in chord_notes:
                            chord_notes.append(note)
                    if chord_notes:
                        events.append((chord_notes, 1.0))
                    i = end_idx + 1
                    continue

            # Pause / bar separator
            if ch == "|":
                events.append(([], 1.0))
                i += 1
                continue

            if ch == "-":
                events.append(([], 0.5))
                i += 1
                continue

            if ch == " ":
                # Collapse multiple spaces into proportional rests
                space_count = 0
                while i < n and line[i] == " ":
                    space_count += 1
                    i += 1
                events.append(([], min(space_count * 0.5, 4.0)))
                continue

            # Single note
            note = CHAR_TO_MIDI.get(ch)
            if note is not None:
                events.append(([note], 1.0))

            i += 1

        # Small breath at end of line
        if events and events[-1][0]:
            events.append(([], 0.5))

    return events


def convert_sheet_to_midi(
    text: str,
    output_path: str,
    bpm: int = 120,
    velocity: int = 80,
    ticks_per_beat: int = 480,
) -> str:
    """
    Convert a QWERTY piano sheet (e.g. from playpianosheets.com) into a .mid file.
    Raises ValueError if no valid notes are found.
    """
    events = parse_qwerty_sheet(text)
    note_count = sum(len(notes) for notes, _ in events)
    if note_count == 0:
        raise ValueError("Nenhuma nota válida encontrada na partitura em texto.")

    mid = mido.MidiFile(ticks_per_beat=ticks_per_beat)
    track = mido.MidiTrack()
    mid.tracks.append(track)

    bpm = max(30, min(300, int(bpm)))
    tempo = mido.bpm2tempo(bpm)
    track.append(mido.MetaMessage("set_tempo", tempo=tempo, time=0))

    # 1 step = half a beat (eighth note)
    step_ticks = ticks_per_beat // 2
    pending_delta = 0

    for notes, step_units in events:
        dur_ticks = max(1, int(round(step_ticks * step_units)))
        if not notes:
            pending_delta += dur_ticks
            continue

        # Note on for all notes in the chord
        for idx, note in enumerate(notes):
            delta = pending_delta if idx == 0 else 0
            track.append(mido.Message("note_on", note=note, velocity=velocity, time=delta))
        pending_delta = 0

        # Hold note for ~85% of step duration, release cleanly
        hold_ticks = max(1, int(round(dur_ticks * 0.85)))
        gap_ticks = max(0, dur_ticks - hold_ticks)
        for idx, note in enumerate(notes):
            delta = hold_ticks if idx == 0 else 0
            track.append(mido.Message("note_off", note=note, velocity=0, time=delta))
        pending_delta += gap_ticks

    track.append(mido.MetaMessage("end_of_track", time=pending_delta))

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    mid.save(output_path)
    return output_path


def sanitize_filename(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]+', "_", name.strip())
    cleaned = cleaned.strip(". ")
    return cleaned or "qwerty_sheet"
