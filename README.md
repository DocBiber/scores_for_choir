# Scores for Choir

Create a **draft** SATB or TTBB arrangement from MusicXML, MIDI, audio, or a
YouTube link. The Windows desktop app creates MusicXML and MIDI files and
renders a PDF preview internally; it does not call a notation editor or PDF
export program.

## Windows standalone app

Run `ScoresForChoir_Setup.exe` to install the application. The installer asks
whether to create a desktop shortcut. The installed app does not require a
separate Python, FFmpeg, Deno, MuseScore, or Sibelius installation.

To build the installer, install Python 3.11 and Inno Setup 6 on Windows 11,
then run `.\build_windows.ps1` in PowerShell. It downloads the application
dependencies, bundles FFmpeg and Deno, and creates
`dist\ScoresForChoir_Setup.exe`.

To run from source instead, install the packages from `requirements.txt` and
start the app with:

```powershell
python desktop_app.py
```

For YouTube input while running from source, install Deno separately; the
standalone Windows build includes it.

The app accepts MusicXML, MIDI, local audio files, and HTTPS YouTube URLs. It
also offers SATB/TTBB, homophonic/polyphonic style, and optional syllable input.
Outputs are MusicXML, MIDI, and a PDF score preview beside the chosen output
name.

## Command line

```powershell
python choir.py "song.musicxml" --voicing SATB --style homophonic --output "result\song"
python choir.py "song.mp3" --voicing TTBB --style polyphonic --output "result\song"
python choir.py "https://www.youtube.com/watch?v=VIDEO_ID" --no-pdf
```

Use `--ranges C4:A5 G3:D5 C3:G4 E2:C4` to customize the four voice ranges,
highest voice first. Notes must include octaves. Use `--lyrics words.txt` to
attach whitespace-separated syllables to successive melody notes; existing
melody lyrics are retained if this option is omitted. Run `python choir.py
--help` for all options.

The PDF is a lightweight preview made by the app itself, not a full-featured
engraving engine. Review note values, accidentals, clefs, and layout before
printing or performing. The arrangement extracts a single draft melody (the
highest note at each available onset) and places four voices at fixed intervals
within their ranges. It does not analyze harmony or produce independent
counterpoint. Polyphonic mode creates a staggered canon. Mixed audio, timing,
key, and lyrics may need substantial correction; MIDI and audio do not reliably
contain notation or lyrics.

The app does not write Sibelius's proprietary `.sib` format. If needed, open
the MusicXML in a notation editor for further editing; MusicXML imports are not
lossless round trips.

Only download or use audio for which you have the necessary rights and
permissions, and comply with the source service's terms.

## Tests

```powershell
python -m unittest -v test_choir
```
