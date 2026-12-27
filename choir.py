"""Create a draft four-part choir score from notation or audio."""

import argparse
import copy
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlparse

from music21 import chord, clef, converter, key, meter, metadata, note, pitch, stream, tempo


VOICES = {
    "SATB": ("Soprano", "Alto", "Tenor", "Bass"),
    "TTBB": ("Tenor 1", "Tenor 2", "Bass 1", "Bass 2"),
}
DEFAULT_RANGES = {
    "SATB": ("C4:A5", "G3:D5", "C3:G4", "E2:C4"),
    "TTBB": ("C3:G4", "B2:F4", "G2:D4", "E2:C4"),
}
INTERVALS = (0, -3, -7, -12)
SCORE_EXTENSIONS = {".xml", ".musicxml", ".mxl", ".mid", ".midi"}
AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".flac", ".ogg", ".aac", ".opus"}
YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be", "www.youtu.be"}


def parse_range(value):
    try:
        lower, upper = value.split(":")
        low_pitch, high_pitch = pitch.Pitch(lower), pitch.Pitch(upper)
        if low_pitch.octave is None or high_pitch.octave is None:
            raise ValueError("Both notes must include an octave")
        low, high = low_pitch.midi, high_pitch.midi
        if low > high:
            raise ValueError("The lower note must precede the upper note")
        return low, high
    except (ValueError, pitch.PitchException) as exc:
        raise ValueError(f"Invalid range {value!r}; use LOW:HIGH, e.g. C4:A5") from exc


def read_source(source, workdir, ffmpeg):
    parsed = urlparse(source)
    if "://" in source:
        if parsed.scheme != "https" or parsed.hostname not in YOUTUBE_HOSTS:
            raise ValueError("Only HTTPS YouTube URLs are supported")
        downloaded = workdir / "youtube.%(ext)s"
        subprocess.run(
            [sys.executable, "-m", "yt_dlp", "--no-playlist", "-f", "bestaudio",
             "-o", str(downloaded), "--", source],
            check=True,
        )
        files = list(workdir.glob("youtube.*"))
        if len(files) != 1:
            raise ValueError("Could not identify the downloaded audio")
        path = files[0]
    else:
        path = Path(source).expanduser().resolve()
        if not path.is_file():
            raise ValueError(f"Input file not found: {path}")
        if path.suffix.lower() in SCORE_EXTENSIONS:
            return converter.parse(str(path))
        if path.suffix.lower() not in AUDIO_EXTENSIONS:
            raise ValueError(f"Unsupported input format: {path.suffix}")

    wav = workdir / "input.wav"
    midi = workdir / "transcription.mid"
    subprocess.run(
        [ffmpeg, "-nostdin", "-y", "-i", str(path), "-ac", "1", "-ar", "22050", str(wav)],
        check=True,
    )
    from basic_pitch.inference import predict

    _, midi_data, _ = predict(str(wav))
    midi_data.write(str(midi))
    return converter.parse(str(midi))


def parse_notes(text):
    from music21 import tinyNotation

    try:
        parsed = tinyNotation.Converter(text.strip()).parse().stream
    except Exception as exc:
        raise ValueError(f"Invalid note text: {exc}") from exc
    score = stream.Score()
    score.insert(0, parsed)
    return score


def melody_events(source):
    events = []
    for element in source.flatten().notes:
        if isinstance(element, chord.Chord):
            selected = note.Note(max(element.pitches, key=lambda p: p.midi))
            selected.duration = copy.deepcopy(element.duration)
        elif isinstance(element, note.Note):
            selected = copy.deepcopy(element)
        else:
            continue
        events.append((element.offset, selected))
    events.sort(key=lambda event: (event[0], -event[1].pitch.midi))
    melody = []
    end = 0
    for offset, selected in events:
        if offset < end or selected.duration.quarterLength <= 0:
            continue
        melody.append((offset, selected))
        end = offset + selected.duration.quarterLength
    if not melody:
        raise ValueError("The input contains no usable notes")
    return melody


def pitch_choices(target, bounds, ceiling):
    low, high = bounds
    choices = [value for value in range(low, min(high, ceiling) + 1)
               if (value - target) % 12 == 0]
    return sorted(choices, key=lambda value: (abs(value - target), -value))


def voice_pitches(melody_pitch, ranges):
    def select(index, ceiling):
        if index == len(ranges):
            return []
        for value in pitch_choices(melody_pitch + INTERVALS[index], ranges[index], ceiling):
            rest = select(index + 1, value)
            if rest is not None:
                return [value, *rest]
        return None

    values = select(0, 127)
    if values is None:
        raise ValueError("Cannot fit the draft into the selected voice ranges without crossing voices")
    return values


def arrange(source, voicing, ranges, style, lyrics=None, stagger=4):
    events = melody_events(source)
    score = stream.Score()
    score.metadata = copy.deepcopy(source.metadata) if source.metadata else metadata.Metadata()
    if not score.metadata.title:
        score.metadata.title = "Choir arrangement"
    parts = []
    for index, name in enumerate(VOICES[voicing]):
        part = stream.Part(id=name)
        part.partName = name
        part.partAbbreviation = name
        part.insert(0, clef.TrebleClef() if index < 2 and voicing == "SATB" else clef.BassClef())
        for cls in (meter.TimeSignature, key.KeySignature, tempo.MetronomeMark):
            original = source.recurse().getElementsByClass(cls).first()
            if original:
                part.insert(0, copy.deepcopy(original))
        parts.append(part)

    syllables = lyrics.split() if lyrics is not None else None
    for event_index, (offset, original) in enumerate(events):
        values = voice_pitches(original.pitch.midi, ranges)
        for index, (part, value) in enumerate(zip(parts, values)):
            generated = copy.deepcopy(original)
            generated.pitch.midi = value
            if index:
                generated.lyrics = []
            elif syllables is not None:
                generated.lyrics = []
                if event_index < len(syllables):
                    generated.lyric = syllables[event_index]
            part.insert(offset + (index * stagger if style == "polyphonic" else 0), generated)
    for part in parts:
        score.insert(0, part)
    return score


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", help="MusicXML, MIDI, audio file, or HTTPS YouTube URL")
    parser.add_argument("--notes", help="Type the melody in tinyNotation, e.g. \"4/4 c'4 d' e' f'2\"")
    parser.add_argument("--voicing", choices=VOICES, default="SATB")
    parser.add_argument("--style", choices=("homophonic", "polyphonic"), default="homophonic",
                        help="Polyphonic creates a staggered canon")
    parser.add_argument("--ranges", nargs=4, metavar=("HIGH", "SECOND", "THIRD", "LOW"),
                        help="Four LOW:HIGH ranges, ordered by voice")
    parser.add_argument("--lyrics", help="UTF-8 text file containing syllables separated by whitespace")
    parser.add_argument("--output", default="choir-score", help="Output filename prefix")
    parser.add_argument("--musescore", default="MuseScore4", help="MuseScore executable for PDF export")
    parser.add_argument("--ffmpeg", default="ffmpeg", help="FFmpeg executable for audio input")
    parser.add_argument("--no-pdf", action="store_true", help="Skip PDF export")
    args = parser.parse_args(argv)
    try:
        if bool(args.source) == bool(args.notes):
            raise ValueError("Provide either a source or --notes")
        ranges = [parse_range(item) for item in (args.ranges or DEFAULT_RANGES[args.voicing])]
        lyrics = Path(args.lyrics).read_text(encoding="utf-8-sig") if args.lyrics else None
        output = Path(args.output).expanduser()
        xml = Path(str(output) + ".musicxml").resolve()
        midi = Path(str(output) + ".mid").resolve()
        pdf = Path(str(output) + ".pdf").resolve()
        if args.source and "://" not in args.source:
            input_path = Path(args.source).expanduser().resolve()
            if input_path in (xml, midi):
                raise ValueError("An output file would overwrite the input")
        xml.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="choir-") as directory:
            source = (parse_notes(args.notes) if args.notes
                      else read_source(args.source, Path(directory), args.ffmpeg))
            score = arrange(source, args.voicing, ranges, args.style, lyrics)
            score.write("musicxml", fp=str(xml))
            score.write("midi", fp=str(midi))
        print(f"MusicXML: {xml}", flush=True)
        print(f"MIDI: {midi}", flush=True)
        if not args.no_pdf:
            subprocess.run([args.musescore, "-o", str(pdf), str(xml)], check=True)
            if not pdf.is_file():
                raise ValueError("MuseScore did not create the PDF")
            print(f"PDF: {pdf}")
        print("Open the MusicXML in Sibelius, review the arrangement, and save it as a .sib file.")
        return 0
    except (ValueError, OSError, ImportError, subprocess.CalledProcessError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
