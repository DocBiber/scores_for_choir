import contextlib
import io
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from music21 import chord, converter, note, stream

import choir
from pdf_export import export_pdf


class ChoirTests(unittest.TestCase):
    def setUp(self):
        self.source = stream.Score()
        part = stream.Part()
        part.insert(0, chord.Chord(["C4", "E4"]))
        part.insert(1, note.Note("F4"))
        self.source.insert(0, part)
        self.ranges = [choir.parse_range(value) for value in choir.DEFAULT_RANGES["SATB"]]

    def test_arrangement_uses_highest_notes_and_assigns_lyrics(self):
        result = choir.arrange(self.source, "SATB", self.ranges, "homophonic", "Hel lo")
        self.assertEqual([p.partName for p in result.parts], list(choir.VOICES["SATB"]))
        for part in result.parts:
            self.assertEqual([n.offset for n in part.notes], [0, 1])
        self.assertEqual([n.lyric for n in result.parts[0].notes], ["Hel", "lo"])
        self.assertTrue(all(not n.lyrics for part in result.parts[1:] for n in part.notes))
        self.assertEqual(result.parts[0].notes[0].pitch.name, "E")

    def test_ttbb_canon_and_ranges(self):
        ranges = [choir.parse_range(value) for value in choir.DEFAULT_RANGES["TTBB"]]
        result = choir.arrange(self.source, "TTBB", ranges, "polyphonic", stagger=4)
        for index, part in enumerate(result.parts):
            self.assertEqual(part.notes[0].offset, index * 4)
            for item in part.notes:
                self.assertLessEqual(ranges[index][0], item.pitch.midi)
                self.assertLessEqual(item.pitch.midi, ranges[index][1])
        for event in range(2):
            pitches = [part.notes[event].pitch.midi for part in result.parts]
            self.assertEqual(pitches, sorted(pitches, reverse=True))

    def test_impossible_ranges_and_invalid_range(self):
        with self.assertRaises(ValueError):
            choir.arrange(self.source, "SATB", [(60, 60)] * 4, "homophonic")
        for value in ("C:A5", "C5:C4", "not-a-range"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                choir.parse_range(value)

    def test_fit_backtracks_to_avoid_crossing(self):
        result = choir.voice_pitches(60, [(60, 72), (69, 69), (65, 65), (60, 60)])
        self.assertEqual(result, [72, 69, 65, 60])

    def test_local_windows_path_is_not_treated_as_url(self):
        with tempfile.TemporaryDirectory() as directory:
            with mock.patch("choir.subprocess.run") as run:
                with self.assertRaisesRegex(ValueError, "Input file not found"):
                    choir.read_source(r"C:\music\song.mp3", Path(directory), "ffmpeg")
                run.assert_not_called()

    def test_rejects_non_youtube_urls(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "YouTube"):
                choir.read_source("https://youtube.com.example.org/song", Path(directory), "ffmpeg")

    def test_audio_transcription_pipeline(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            audio = folder / "song.mp3"
            audio.touch()
            midi = mock.Mock()
            inference = types.ModuleType("basic_pitch.inference")
            inference.predict = mock.Mock(return_value=(None, midi, None))
            with mock.patch.dict("sys.modules", {"basic_pitch": types.ModuleType("basic_pitch"),
                                                "basic_pitch.inference": inference}):
                with mock.patch("choir.subprocess.run") as run, mock.patch("choir.converter.parse") as parse:
                    choir.read_source(str(audio), folder, "ffmpeg")
            self.assertEqual(run.call_args.args[0][:4], ["ffmpeg", "-nostdin", "-y", "-i"])
            inference.predict.assert_called_once_with(str(folder / "input.wav"))
            midi.write.assert_called_once_with(str(folder / "transcription.mid"))
            parse.assert_called_once_with(str(folder / "transcription.mid"))

    def test_youtube_download_is_passed_as_argument(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            url = "https://youtu.be/example"
            downloader = mock.MagicMock()
            downloader.__enter__.return_value = downloader

            def download(urls):
                self.assertEqual(urls, [url])
                (folder / "youtube.webm").touch()

            inference = types.ModuleType("basic_pitch.inference")
            inference.predict = mock.Mock(return_value=(None, mock.Mock(), None))
            downloader.download.side_effect = download
            with mock.patch.dict("sys.modules", {"basic_pitch": types.ModuleType("basic_pitch"),
                                                "basic_pitch.inference": inference}):
                def execute(command, **kwargs):
                    if command[0] == "ffmpeg":
                        return None

                with mock.patch("choir.yt_dlp.YoutubeDL", return_value=downloader) as youtube_dl:
                    with mock.patch("choir.subprocess.run", side_effect=execute) as run:
                        with mock.patch("choir.converter.parse"):
                            choir.read_source(url, folder, "ffmpeg")
            self.assertEqual(youtube_dl.call_args.args[0]["format"], "bestaudio")
            self.assertTrue(youtube_dl.call_args.args[0]["noplaylist"])
            self.assertEqual(run.call_args.args[0][0], "ffmpeg")

    def test_internal_pdf_export_writes_a_pdf(self):
        score = choir.arrange(self.source, "SATB", self.ranges, "homophonic")
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "score.pdf"
            export_pdf(score, destination)
            data = destination.read_bytes()
        self.assertTrue(data.startswith(b"%PDF-1.4"))
        self.assertIn(b"%%EOF", data)

    def test_musicxml_cli_round_trip_and_overwrite_guard(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            original = folder / "input.musicxml"
            self.source.write("musicxml", fp=str(original))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(choir.main([str(original), "--no-pdf", "--output", str(folder / "output")]), 0)
            result = converter.parse(str(folder / "output.musicxml"))
            midi_result = converter.parse(str(folder / "output.mid"))
            self.assertEqual(len(result.parts), 4)
            self.assertEqual(len(midi_result.parts), 4)
            self.assertEqual([len(part.recurse().notes) for part in midi_result.parts], [2] * 4)
            before = original.read_bytes()
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(choir.main([str(original), "--no-pdf", "--output", str(folder / "input")]), 1)
            self.assertEqual(original.read_bytes(), before)

    def test_cli_writes_pdf_without_external_engraver(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            original = folder / "input.musicxml"
            self.source.write("musicxml", fp=str(original))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(choir.main([str(original), "--output", str(folder / "output")]), 0)
            self.assertTrue((folder / "output.pdf").read_bytes().startswith(b"%PDF-1.4"))

    def test_midi_input_is_not_overwritten_by_output(self):
        with tempfile.TemporaryDirectory() as directory:
            original = Path(directory) / "song.mid"
            original.write_bytes(b"keep this input")
            before = original.read_bytes()
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(choir.main([str(original), "--no-pdf", "--output", str(original.with_suffix(""))]), 1)
            self.assertEqual(original.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
