# Scores for Choir

Create a **draft** SATB or TTBB arrangement from MusicXML, MIDI, audio, or a
YouTube link. Review and edit the result in Sibelius. This is a command-line
application, not a fully automatic choir arranger.

## Windows 11 setup

1. Install 64-bit Python 3.11, FFmpeg and MuseScore 4. Add FFmpeg to `PATH`.
2. In PowerShell, from this folder:

   ```powershell
   py -3.11 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   ```

3. Use `--musescore` with the full path to `MuseScore4.exe` if MuseScore is
   not on `PATH`. YouTube downloads may also require the JavaScript runtime
   described in the [yt-dlp documentation](https://github.com/yt-dlp/yt-dlp).

## Create an arrangement

```powershell
python choir.py "song.musicxml" --voicing SATB --style homophonic --output "result\song" --musescore "C:\Program Files\MuseScore 4\bin\MuseScore4.exe"
python choir.py "song.mp3" --voicing TTBB --style polyphonic --output "result\song" --musescore "C:\Program Files\MuseScore 4\bin\MuseScore4.exe"
python choir.py "https://www.youtube.com/watch?v=VIDEO_ID" --no-pdf
```

Or type the melody yourself with [tinyNotation](https://www.music21.org/music21docs/moduleReference/moduleTinyNotation.html)
(lowercase `c` is C4, `c'` is C5, a trailing number is the note length):

```powershell
python choir.py --notes "4/4 c'4 d' e' f'2 g'4 f' e' d'2" --voicing SATB --output "result\mysong" --no-pdf
```

Only download or use audio for which you have the necessary rights and
permissions, and comply with the source service's terms. Audio is decoded
locally with FFmpeg and transcribed using Spotify's Basic Pitch. Its output is
an approximation: mixed music, timing, key, and lyrics may need substantial
correction. MIDI and audio do not reliably contain notation or lyrics.

The tool extracts a single draft melody (the highest note at each available
onset), then places four voices at fixed intervals within their ranges. It
does not analyze harmony or produce independent counterpoint. Homophonic
voices share rhythms; polyphonic mode makes a staggered canon. Review pitches,
voice leading, rhythm, clefs, and words before use.

Customize the four voice ranges, highest voice first, with `--ranges`, for
example `--ranges C4:A5 G3:D5 C3:G4 E2:C4`. Notes must include octaves. If
the pitches cannot fit without crossing voices, the program reports an error.
Use `--lyrics words.txt` to attach whitespace-separated syllables to successive
melody notes; existing melody lyrics are retained if this option is omitted.
Run `python choir.py --help` for all options.

The program writes MusicXML and MIDI, and unless `--no-pdf` is specified, asks
MuseScore to render a PDF. The MIDI file contains the four generated voices for
playback or use in other music software; it does not preserve lyrics, notation
layout, or engraving. If PDF export fails, the MusicXML and MIDI remain
available.
Open that MusicXML in Sibelius, make corrections, and **Save As `.sib`**.
The program does not write Sibelius's proprietary format itself. Check
formatting and notation after importing; MusicXML is not a lossless Sibelius
round trip.

## Tests

```powershell
python -m unittest -v test_choir
```
