"""Qt6 dialogs for conversion options, chapter selection, progress, and diagnostics."""

import os
import threading

from qt.core import (
    QCheckBox,
    QComboBox,
    QDesktopServices,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QThread,
    QUrl,
    QVBoxLayout,
    Qt,
    pyqtSignal,
)

from .config import ENGINE_CHOICES, OUTPUT_FORMAT_CHOICES
from .device_transfer import detect_kobo_devices
from .epub_parser import EpubBook
from .packager import find_ffmpeg, find_ffprobe
from .pipeline import ConversionOptions, ConversionResult, convert_epub_to_audiobook
from .tts_engines import ENGINE_REGISTRY, check_all_engines, create_engine


VOICE_KEY_BY_ENGINE = {
    'edge_tts': 'edge_voice',
    'kokoro': 'kokoro_voice',
    'piper': '',
    'openai_compatible': 'openai_voice',
}

SPEED_KEY_BY_ENGINE = {
    'edge_tts': 'edge_speed',
    'kokoro': 'kokoro_speed',
    'piper': 'piper_speed',
    'openai_compatible': 'openai_speed',
}


class ConvertAudiobookDialog(QDialog):
    """Per-book conversion dialog allowing engine, format, voice, and chapter selection."""

    def __init__(self, parent, parsed_book: EpubBook, book_meta: dict, settings: dict):
        super().__init__(parent)
        self.parsed_book = parsed_book
        self.book_meta = book_meta
        self.settings = dict(settings)
        self.detected_kobos = detect_kobo_devices()

        title = book_meta.get('title') or parsed_book.title
        authors = ', '.join(book_meta.get('authors') or parsed_book.authors)
        self.setWindowTitle(f'Audiobook Forge — {title}')
        self.resize(680, 620)

        layout = QVBoxLayout(self)

        header = QLabel(f'<b>{title}</b><br>by {authors}', self)
        header.setWordWrap(True)
        layout.addWidget(header)

        # Engine & output group
        grp_opts = QGroupBox('TTS Engine & Output Format', self)
        form = QFormLayout(grp_opts)

        self.engine_combo = QComboBox(self)
        for eid, label in ENGINE_CHOICES:
            self.engine_combo.addItem(label, eid)
        idx = self.engine_combo.findData(self.settings.get('default_engine', 'edge_tts'))
        if idx >= 0:
            self.engine_combo.setCurrentIndex(idx)
        self.engine_combo.currentIndexChanged.connect(self._on_engine_changed)
        form.addRow('TTS Engine:', self.engine_combo)

        self.engine_status_lbl = QLabel(self)
        self.engine_status_lbl.setWordWrap(True)
        form.addRow('Engine Status:', self.engine_status_lbl)

        row_vs = QHBoxLayout()
        self.voice_combo = QComboBox(self)
        self.voice_combo.setEditable(True)
        self.speed_spin = QDoubleSpinBox(self)
        self.speed_spin.setRange(0.5, 2.5)
        self.speed_spin.setSingleStep(0.05)
        row_vs.addWidget(self.voice_combo, 1)
        row_vs.addWidget(QLabel('Speed:', self))
        row_vs.addWidget(self.speed_spin)
        form.addRow('Voice / Speed:', row_vs)

        self.format_combo = QComboBox(self)
        for fid, label in OUTPUT_FORMAT_CHOICES:
            self.format_combo.addItem(label, fid)
        fidx = self.format_combo.findData(self.settings.get('default_output_format', 'kobo_mp3z'))
        if fidx >= 0:
            self.format_combo.setCurrentIndex(fidx)
        self.format_combo.currentIndexChanged.connect(self._on_format_changed)
        form.addRow('Output Format:', self.format_combo)

        row_out = QHBoxLayout()
        self.output_dir_edit = QLineEdit(self.settings.get('output_dir', ''), self)
        browse_btn = QPushButton('Browse...', self)
        browse_btn.clicked.connect(self._browse_output)
        row_out.addWidget(self.output_dir_edit, 1)
        row_out.addWidget(browse_btn)
        form.addRow('Output Folder:', row_out)

        if self.detected_kobos:
            kobo_label = f'Copy .mp3z to connected {self.detected_kobos[0].name} ({self.detected_kobos[0].mount_path})'
        else:
            kobo_label = 'Copy .mp3z to connected Kobo (no Kobo detected right now)'
        self.transfer_kobo_cb = QCheckBox(kobo_label, self)
        self.transfer_kobo_cb.setChecked(bool(self.settings.get('auto_transfer_kobo', True) and self.detected_kobos))
        self.transfer_kobo_cb.setEnabled(bool(self.detected_kobos))
        form.addRow(self.transfer_kobo_cb)

        layout.addWidget(grp_opts)

        # Chapters group
        grp_chap = QGroupBox(f'Chapters ({len(parsed_book.chapters)} found)', self)
        chap_vbox = QVBoxLayout(grp_chap)

        btn_row = QHBoxLayout()
        btn_story = QPushButton('Story Chapters Only', self)
        btn_story.clicked.connect(self._select_story_chapters)
        btn_all = QPushButton('Select All', self)
        btn_all.clicked.connect(lambda: self._set_all_chapters(True))
        btn_none = QPushButton('Select None', self)
        btn_none.clicked.connect(lambda: self._set_all_chapters(False))
        btn_row.addWidget(btn_story)
        btn_row.addWidget(btn_all)
        btn_row.addWidget(btn_none)
        btn_row.addStretch(1)
        chap_vbox.addLayout(btn_row)

        self.chapter_list = QListWidget(self)
        for ch in parsed_book.chapters:
            item = QListWidgetItem(f'{ch.index + 1:02d}. {ch.title}  ({ch.char_count:,} chars)')
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if ch.selected_by_default else Qt.CheckState.Unchecked)
            item.setData(Qt.ItemDataRole.UserRole, ch.index)
            self.chapter_list.addItem(item)
        chap_vbox.addWidget(self.chapter_list, 1)
        layout.addWidget(grp_chap, 1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText('Generate Audiobook')
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._on_engine_changed()
        self._on_format_changed()

    def _browse_output(self):
        path = QFileDialog.getExistingDirectory(
            self,
            'Select Output Folder',
            self.output_dir_edit.text() or os.path.expanduser('~'),
        )
        if path:
            self.output_dir_edit.setText(path)

    def _on_engine_changed(self):
        eid = self.engine_combo.currentData()
        cls = ENGINE_REGISTRY[eid]
        self.voice_combo.clear()
        self.voice_combo.addItems(cls.option.voices)
        voice_key = VOICE_KEY_BY_ENGINE.get(eid, '')
        if voice_key:
            self.voice_combo.setEnabled(True)
            self.voice_combo.setCurrentText(self.settings.get(voice_key) or cls.option.default_voice)
        else:
            self.voice_combo.setCurrentText('(uses configured Piper .onnx model)')
            self.voice_combo.setEnabled(False)

        speed_key = SPEED_KEY_BY_ENGINE.get(eid, '')
        if speed_key:
            self.speed_spin.setValue(float(self.settings.get(speed_key, 1.0)))

        status = create_engine(eid, self.settings).check_available()
        color = '#1b7f4b' if status.available else '#b45309'
        prefix = 'Ready' if status.available else 'Needs setup'
        self.engine_status_lbl.setText(f'<span style="color:{color};"><b>{prefix}:</b> {status.detail}</span>')

    def _on_format_changed(self):
        fmt = self.format_combo.currentData()
        supports_kobo = fmt in ('kobo_mp3z', 'kobo_mp3z_and_m4b')
        self.transfer_kobo_cb.setEnabled(bool(self.detected_kobos) and supports_kobo)

    def _set_all_chapters(self, checked: bool):
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        for i in range(self.chapter_list.count()):
            self.chapter_list.item(i).setCheckState(state)

    def _select_story_chapters(self):
        by_idx = {ch.index: ch for ch in self.parsed_book.chapters}
        for i in range(self.chapter_list.count()):
            item = self.chapter_list.item(i)
            idx = item.data(Qt.ItemDataRole.UserRole)
            ch = by_idx.get(idx)
            state = Qt.CheckState.Checked if (ch and ch.selected_by_default) else Qt.CheckState.Unchecked
            item.setCheckState(state)

    def _on_accept(self):
        if not self.selected_chapter_indices():
            self.engine_status_lbl.setText('<span style="color:#b91c1c;">Select at least one chapter to convert.</span>')
            return
        self.accept()

    def selected_chapter_indices(self) -> list[int]:
        indices: list[int] = []
        for i in range(self.chapter_list.count()):
            item = self.chapter_list.item(i)
            if item.checkState() == Qt.CheckState.Checked:
                indices.append(int(item.data(Qt.ItemDataRole.UserRole)))
        return indices

    def build_options(self) -> ConversionOptions:
        eid = self.engine_combo.currentData()
        eng_settings = dict(self.settings)
        voice_key = VOICE_KEY_BY_ENGINE.get(eid, '')
        if voice_key:
            eng_settings[voice_key] = self.voice_combo.currentText().strip()
        speed_key = SPEED_KEY_BY_ENGINE.get(eid, '')
        if speed_key:
            eng_settings[speed_key] = float(self.speed_spin.value())

        kobo_mount = self.detected_kobos[0].target_dir if (self.detected_kobos and self.transfer_kobo_cb.isChecked()) else ''
        return ConversionOptions(
            engine_id=eid,
            output_format=self.format_combo.currentData(),
            output_dir=self.output_dir_edit.text().strip() or self.settings.get('output_dir', ''),
            bitrate=self.settings.get('bitrate', '96k'),
            channels=int(self.settings.get('channels', 1)),
            max_chunk_chars=int(self.settings.get('max_chunk_chars', 1800)),
            kobo_max_mb=int(self.settings.get('kobo_max_mb', 180)),
            selected_chapter_indices=self.selected_chapter_indices(),
            transfer_to_kobo=bool(self.transfer_kobo_cb.isChecked() and self.transfer_kobo_cb.isEnabled()),
            kobo_mount_path=kobo_mount,
            extra_export_dir=self.settings.get('extra_export_dir', ''),
            engine_settings=eng_settings,
            ffmpeg_path=self.settings.get('ffmpeg_path', ''),
        )


class _ConversionWorker(QThread):
    progress_sig = pyqtSignal(int, int, str)
    log_sig = pyqtSignal(str)
    finished_sig = pyqtSignal(object)
    error_sig = pyqtSignal(str)

    def __init__(self, epub_path: str, options: ConversionOptions, book_meta: dict, cover_bytes: bytes | None, cancel_event: threading.Event):
        super().__init__()
        self.epub_path = epub_path
        self.options = options
        self.book_meta = book_meta
        self.cover_bytes = cover_bytes
        self.cancel_event = cancel_event

    def run(self):
        try:
            result = convert_epub_to_audiobook(
                self.epub_path,
                self.options,
                book_meta=self.book_meta,
                cover_bytes=self.cover_bytes,
                progress_cb=lambda cur, tot, msg: self.progress_sig.emit(cur, tot, msg),
                log_cb=lambda msg: self.log_sig.emit(msg),
                cancel_event=self.cancel_event,
            )
            self.finished_sig.emit(result)
        except Exception as exc:
            self.error_sig.emit(str(exc))


class ConversionProgressDialog(QDialog):
    """Live progress and log viewer while generating audiobook files."""

    def __init__(self, parent, epub_path: str, options: ConversionOptions, book_meta: dict, cover_bytes: bytes | None):
        super().__init__(parent)
        self.setWindowTitle('Audiobook Forge — Generating Audiobook')
        self.resize(620, 420)
        self.options = options
        self.result: ConversionResult | None = None
        self.error_message: str = ''
        self.cancel_event = threading.Event()

        vbox = QVBoxLayout(self)
        self.status_lbl = QLabel('Starting TTS synthesis...', self)
        self.status_lbl.setWordWrap(True)
        vbox.addWidget(self.status_lbl)

        self.progress_bar = QProgressBar(self)
        self.progress_bar.setRange(0, max(1, len(options.selected_chapter_indices or [1])))
        vbox.addWidget(self.progress_bar)

        self.log_box = QPlainTextEdit(self)
        self.log_box.setReadOnly(True)
        vbox.addWidget(self.log_box, 1)

        btn_row = QHBoxLayout()
        self.open_dir_btn = QPushButton('Open Output Folder', self)
        self.open_dir_btn.setEnabled(False)
        self.open_dir_btn.clicked.connect(self._open_output_dir)

        self.cancel_close_btn = QPushButton('Cancel', self)
        self.cancel_close_btn.clicked.connect(self._on_cancel_or_close)

        btn_row.addWidget(self.open_dir_btn)
        btn_row.addStretch(1)
        btn_row.addWidget(self.cancel_close_btn)
        vbox.addLayout(btn_row)

        self._done = False
        self.worker = _ConversionWorker(epub_path, options, book_meta, cover_bytes, self.cancel_event)
        self.worker.progress_sig.connect(self._on_progress)
        self.worker.log_sig.connect(self._on_log)
        self.worker.finished_sig.connect(self._on_finished)
        self.worker.error_sig.connect(self._on_error)
        self.worker.start()

    def _on_progress(self, current: int, total: int, message: str):
        self.progress_bar.setMaximum(max(1, total))
        self.progress_bar.setValue(current)
        self.status_lbl.setText(message)

    def _on_log(self, msg: str):
        self.log_box.appendPlainText(msg)

    def _on_finished(self, result: ConversionResult):
        self._done = True
        self.result = result
        self.progress_bar.setValue(self.progress_bar.maximum())
        self.status_lbl.setText(f'Finished! Generated {len(result.output_files)} output file(s).')
        self.open_dir_btn.setEnabled(True)
        self.cancel_close_btn.setText('Close')

    def _on_error(self, err: str):
        self._done = True
        self.error_message = err
        self.status_lbl.setText(f'Stopped: {err}')
        self.log_box.appendPlainText(f'ERROR: {err}')
        self.cancel_close_btn.setText('Close')

    def _open_output_dir(self):
        if os.path.isdir(self.options.output_dir):
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.options.output_dir))

    def _on_cancel_or_close(self):
        if not self._done:
            self.cancel_event.set()
            self.status_lbl.setText('Cancelling after current chunk...')
            self.cancel_close_btn.setEnabled(False)
            return
        if self.result is not None:
            self.accept()
        else:
            self.reject()

    def closeEvent(self, event):
        if not self._done:
            self.cancel_event.set()
            self.worker.wait(3000)
        super().closeEvent(event)


class EngineCheckDialog(QDialog):
    """Diagnostic dialog showing FFmpeg, TTS engine availability, and Kobo status."""

    def __init__(self, parent, settings: dict):
        super().__init__(parent)
        self.setWindowTitle('Audiobook Forge — System & Engine Check')
        self.resize(620, 420)

        vbox = QVBoxLayout(self)
        report = QPlainTextEdit(self)
        report.setReadOnly(True)

        ffmpeg = find_ffmpeg(settings.get('ffmpeg_path', ''))
        ffprobe = find_ffprobe(ffmpeg)
        lines = [
            '=== Audio Tools ===',
            f'FFmpeg : {ffmpeg or "NOT FOUND (required)"}',
            f'FFprobe: {ffprobe or "NOT FOUND (optional, recommended)"}',
            '',
            '=== TTS Engines ===',
        ]
        for st in check_all_engines(settings):
            mark = 'OK' if st.available else 'MISSING'
            lines.append(f'[{mark}] {st.display_name}')
            lines.append(f'       {st.detail}')

        lines.extend(['', '=== Connected e-Readers ==='])
        kobos = detect_kobo_devices()
        if kobos:
            for dev in kobos:
                lines.append(f'[OK] {dev.name} at {dev.mount_path}')
                lines.append(f'     Target for .mp3z: {dev.target_dir}')
        else:
            lines.append('[--] No Kobo e-reader detected over USB.')

        report.setPlainText('\n'.join(lines))
        vbox.addWidget(report, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, self)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        vbox.addWidget(buttons)
