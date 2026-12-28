"""Windows desktop interface for Scores for Choir."""

import queue
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
import traceback
import wave
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import choir
import imageio_ffmpeg
import yt_dlp
from pdf_export import export_pdf


class ChoirApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Scores for Choir")
        self.minsize(620, 340)
        self.columnconfigure(1, weight=1)
        self.result_queue = queue.Queue()
        self._build_form()
        self.after(100, self._check_result)

    def _build_form(self):
        padding = {"padx": 10, "pady": 6}
        ttk.Label(self, text="MusicXML, MIDI, Audio-Datei oder YouTube-URL").grid(
            row=0, column=0, sticky="w", **padding
        )
        self.source = tk.StringVar()
        ttk.Entry(self, textvariable=self.source).grid(row=0, column=1, sticky="ew", **padding)
        ttk.Button(self, text="Datei wählen…", command=self._browse_source).grid(
            row=0, column=2, **padding
        )

        ttk.Label(self, text="Speichern als").grid(row=1, column=0, sticky="w", **padding)
        self.output = tk.StringVar(value=str(Path.home() / "choir-score"))
        ttk.Entry(self, textvariable=self.output).grid(row=1, column=1, sticky="ew", **padding)
        ttk.Button(self, text="…", command=self._browse_output).grid(row=1, column=2, **padding)

        ttk.Label(self, text="Besetzung").grid(row=2, column=0, sticky="w", **padding)
        self.voicing = tk.StringVar(value="SATB")
        ttk.Combobox(self, textvariable=self.voicing, values=tuple(choir.VOICES),
                     state="readonly", width=14).grid(row=2, column=1, sticky="w", **padding)
        self.voicing.trace_add("write", self._update_default_ranges)
        ttk.Label(self, text="Satz").grid(row=3, column=0, sticky="w", **padding)
        self.style = tk.StringVar(value="homophonic")
        ttk.Combobox(self, textvariable=self.style, values=("homophonic", "polyphonic"),
                     state="readonly", width=14).grid(row=3, column=1, sticky="w", **padding)

        ttk.Label(self, text="Stimmumfänge (hoch nach tief)").grid(
            row=4, column=0, sticky="w", **padding
        )
        self.ranges = tk.StringVar(value=" ".join(choir.DEFAULT_RANGES["SATB"]))
        ttk.Entry(self, textvariable=self.ranges).grid(row=4, column=1, sticky="ew", **padding)

        ttk.Label(self, text="Silbentext (optional)").grid(row=5, column=0, sticky="w", **padding)
        self.lyrics = tk.StringVar()
        ttk.Entry(self, textvariable=self.lyrics).grid(row=5, column=1, sticky="ew", **padding)
        ttk.Button(self, text="Datei wählen…", command=self._browse_lyrics).grid(
            row=5, column=2, **padding
        )

        self.status = tk.StringVar(value="Bereit")
        ttk.Label(self, textvariable=self.status, wraplength=560).grid(
            row=6, column=0, columnspan=3, sticky="w", **padding
        )
        self.generate_button = ttk.Button(self, text="Notensatz erstellen", command=self._generate)
        self.generate_button.grid(row=7, column=1, sticky="e", **padding)

    def _update_default_ranges(self, *_):
        ranges = choir.DEFAULT_RANGES.get(self.voicing.get())
        if ranges:
            self.ranges.set(" ".join(ranges))

    def _browse_source(self):
        selected = filedialog.askopenfilename(
            filetypes=(("Musikdateien", "*.musicxml *.xml *.mxl *.mid *.midi *.mp3 *.wav *.m4a *.flac *.ogg *.aac *.opus"),
                       ("Alle Dateien", "*.*"))
        )
        if selected:
            self.source.set(selected)

    def _browse_output(self):
        selected = filedialog.asksaveasfilename(
            defaultextension=".musicxml",
            filetypes=(("MusicXML", "*.musicxml"),),
            initialfile="choir-score.musicxml",
        )
        if selected:
            self.output.set(str(Path(selected).with_suffix("")))

    def _browse_lyrics(self):
        selected = filedialog.askopenfilename(
            filetypes=(("Textdateien", "*.txt"), ("Alle Dateien", "*.*"))
        )
        if selected:
            self.lyrics.set(selected)

    def _generate(self):
        source = self.source.get().strip()
        output = self.output.get().strip()
        if not source or not output:
            messagebox.showerror("Eingabe fehlt", "Bitte Quelle und Speicherort angeben.")
            return
        lyrics_path = self.lyrics.get().strip()
        self.generate_button.configure(state="disabled")
        self.status.set("Erstelle Notensatz… Bei Audio kann die Analyse einige Minuten dauern.")
        threading.Thread(
            target=self._generate_worker,
            args=(source, Path(output).expanduser(), self.voicing.get(), self.style.get(),
                  self.ranges.get(), lyrics_path),
            daemon=True,
        ).start()

    def _generate_worker(self, source, output, voicing, style, ranges_text, lyrics_path):
        try:
            range_values = ranges_text.split()
            if len(range_values) != 4:
                raise ValueError("Bitte genau vier Stimmumfänge im Format C4:A5 eingeben.")
            ranges = [choir.parse_range(value) for value in range_values]
            lyrics = Path(lyrics_path).read_text(encoding="utf-8-sig") if lyrics_path else None
            xml = Path(str(output) + ".musicxml").resolve()
            midi = Path(str(output) + ".mid").resolve()
            pdf = Path(str(output) + ".pdf").resolve()
            if "://" not in source:
                input_path = Path(source).expanduser().resolve()
                if input_path in (xml, midi):
                    raise ValueError("Der Speicherort würde die Quelldatei überschreiben.")
            xml.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix="choir-") as directory:
                score = choir.arrange(
                    choir.read_source(source, Path(directory), _ffmpeg_path()),
                    voicing, ranges, style, lyrics
                )
                score.write("musicxml", fp=str(xml))
                score.write("midi", fp=str(midi))
                export_pdf(score, pdf)
            self.result_queue.put((True, f"Fertig. Dateien gespeichert:\n{xml}\n{midi}\n{pdf}"))
        except (
            ValueError,
            OSError,
            ImportError,
            RuntimeError,
            choir.exceptions21.Music21Exception,
            subprocess.CalledProcessError,
            yt_dlp.utils.DownloadError,
        ) as exc:
            self.result_queue.put((False, str(exc)))

    def _check_result(self):
        try:
            success, message = self.result_queue.get_nowait()
        except queue.Empty:
            self.after(100, self._check_result)
            return
        self.generate_button.configure(state="normal")
        self.status.set(message)
        if success:
            messagebox.showinfo("Notensatz erstellt", message)
        else:
            messagebox.showerror("Erstellung fehlgeschlagen", message)
        self.after(100, self._check_result)


def _ffmpeg_path():
    return imageio_ffmpeg.get_ffmpeg_exe()


def main():
    ChoirApp().mainloop()


def _self_test(report_path):
    try:
        with tempfile.TemporaryDirectory(prefix="choir-selftest-") as directory:
            folder = Path(directory)
            audio = folder / "silence.wav"
            with wave.open(str(audio), "wb") as wav:
                wav.setparams((1, 2, 22050, 22050, "NONE", "not compressed"))
                wav.writeframes(b"\0\0" * 22050)
            choir.read_source(str(audio), folder, _ffmpeg_path())
        Path(report_path).write_text("OK", encoding="utf-8")
        return 0
    except Exception:
        Path(report_path).write_text(traceback.format_exc(), encoding="utf-8")
        return 1


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--self-test":
        sys.exit(_self_test(sys.argv[2]))
    main()
