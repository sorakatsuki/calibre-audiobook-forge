"""Plugin configuration defaults and tabbed Qt6 Preferences UI."""

import os

from qt.core import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
from calibre.utils.config import JSONConfig

from .tts_engines import (
    EdgeTTSEngine,
    KokoroEngine,
    OpenAICompatibleEngine,
    PiperEngine,
)


def _default_output_dir() -> str:
    home = os.path.expanduser('~')
    return os.path.join(home, 'Audiobooks')


OUTPUT_FORMAT_CHOICES = [
    ('kobo_mp3z', 'Kobo Audiobook (.mp3z)'),
    ('m4b', 'Standard Chaptered Audiobook (.m4b)'),
    ('mp3_folder', 'Numbered MP3 Folder + Playlist (.m3u)'),
    ('kobo_mp3z_and_m4b', 'Both Kobo (.mp3z) & Standard (.m4b)'),
]

ENGINE_CHOICES = [
    (EdgeTTSEngine.option.engine_id, EdgeTTSEngine.option.display_name),
    (KokoroEngine.option.engine_id, KokoroEngine.option.display_name),
    (PiperEngine.option.engine_id, PiperEngine.option.display_name),
    (OpenAICompatibleEngine.option.engine_id, OpenAICompatibleEngine.option.display_name),
]

DEFAULT_SETTINGS = {
    'output_dir': _default_output_dir(),
    'default_output_format': 'kobo_mp3z',
    'default_engine': 'edge_tts',
    'bitrate': '96k',
    'channels': 1,
    'kobo_max_mb': 180,
    'max_chunk_chars': 1800,
    'add_to_calibre_library': False,
    'ffmpeg_path': '',
    'external_python': '',
    # Edge TTS
    'edge_voice': EdgeTTSEngine.option.default_voice,
    'edge_speed': 1.0,
    # Kokoro
    'kokoro_voice': KokoroEngine.option.default_voice,
    'kokoro_speed': 1.0,
    'kokoro_lang': 'en-us',
    'kokoro_cuda': False,
    'kokoro_model_path': '',
    'kokoro_voices_path': '',
    # Piper
    'piper_binary': '',
    'piper_model': '',
    'piper_speaker': '',
    'piper_speed': 1.0,
    # OpenAI-compatible
    'openai_base_url': 'http://localhost:8880/v1',
    'openai_api_key': '',
    'openai_model': 'kokoro',
    'openai_voice': OpenAICompatibleEngine.option.default_voice,
    'openai_speed': 1.0,
    # e-Reader transfer
    'auto_transfer_kobo': True,
    'extra_export_dir': '',
}

PREFS_NAME = 'plugins/audiobook_forge'
prefs = JSONConfig(PREFS_NAME)
for _k, _v in DEFAULT_SETTINGS.items():
    prefs.defaults[_k] = _v


def snapshot_settings() -> dict:
    """Return a plain dict copy of all persisted plugin preferences."""
    return {k: prefs[k] for k in DEFAULT_SETTINGS}


class ConfigWidget(QWidget):
    """Tabbed Preferences widget shown in Calibre's Customize Plugin dialog."""

    def __init__(self):
        super().__init__()
        outer = QVBoxLayout(self)
        self.tabs = QTabWidget(self)
        outer.addWidget(self.tabs, 1)

        self._build_general_tab()
        self._build_engines_tab()
        self._build_ereader_tab()
        self._load_values()

    def _browse_dir(self, line_edit: QLineEdit, caption: str):
        path = QFileDialog.getExistingDirectory(self, caption, line_edit.text() or os.path.expanduser('~'))
        if path:
            line_edit.setText(path)

    def _browse_file(self, line_edit: QLineEdit, caption: str, file_filter: str = 'All Files (*)'):
        start = line_edit.text() or os.path.expanduser('~')
        path, _ = QFileDialog.getOpenFileName(self, caption, start, file_filter)
        if path:
            line_edit.setText(path)

    def _path_row(self, line_edit: QLineEdit, browse_fn) -> QHBoxLayout:
        row = QHBoxLayout()
        btn = QPushButton('Browse...', self)
        btn.clicked.connect(browse_fn)
        row.addWidget(line_edit, 1)
        row.addWidget(btn)
        return row

    def _build_general_tab(self):
        tab = QWidget(self)
        vbox = QVBoxLayout(tab)

        grp_out = QGroupBox('Output & Audio Encoding', tab)
        form_out = QFormLayout(grp_out)

        self.output_dir_edit = QLineEdit(self)
        form_out.addRow(
            'Output Folder:',
            self._path_row(self.output_dir_edit, lambda: self._browse_dir(self.output_dir_edit, 'Select Audiobook Output Folder')),
        )

        self.format_combo = QComboBox(self)
        for fid, label in OUTPUT_FORMAT_CHOICES:
            self.format_combo.addItem(label, fid)
        form_out.addRow('Default Output Format:', self.format_combo)

        self.bitrate_combo = QComboBox(self)
        for br in ('48k', '64k', '96k', '128k', '192k'):
            self.bitrate_combo.addItem(br, br)
        form_out.addRow('Audio Bitrate:', self.bitrate_combo)

        self.channels_combo = QComboBox(self)
        self.channels_combo.addItem('Mono (Recommended for speech, smaller files)', 1)
        self.channels_combo.addItem('Stereo', 2)
        form_out.addRow('Channels:', self.channels_combo)

        self.kobo_max_mb_spin = QSpinBox(self)
        self.kobo_max_mb_spin.setRange(0, 2000)
        self.kobo_max_mb_spin.setSuffix(' MiB (0 = no split)')
        form_out.addRow('Kobo .mp3z Split Limit:', self.kobo_max_mb_spin)

        self.max_chunk_spin = QSpinBox(self)
        self.max_chunk_spin.setRange(300, 5000)
        self.max_chunk_spin.setSingleStep(100)
        self.max_chunk_spin.setSuffix(' chars')
        form_out.addRow('Max TTS Chunk Length:', self.max_chunk_spin)

        self.add_to_calibre_cb = QCheckBox(
            'Attach generated .m4b / .mp3z back to the Calibre book record',
            self,
        )
        form_out.addRow(self.add_to_calibre_cb)
        vbox.addWidget(grp_out)

        grp_tools = QGroupBox('External Tools (FFmpeg & External Python)', tab)
        form_tools = QFormLayout(grp_tools)

        self.ffmpeg_edit = QLineEdit(self)
        self.ffmpeg_edit.setPlaceholderText('Leave blank to auto-detect `ffmpeg` from PATH')
        form_tools.addRow(
            'FFmpeg Executable:',
            self._path_row(self.ffmpeg_edit, lambda: self._browse_file(self.ffmpeg_edit, 'Select ffmpeg Executable')),
        )

        self.python_edit = QLineEdit(self)
        self.python_edit.setPlaceholderText('Python venv executable for Kokoro / edge-tts (e.g. ~/.audiobook-forge-venv/...)')
        form_tools.addRow(
            'External Python:',
            self._path_row(self.python_edit, lambda: self._browse_file(self.python_edit, 'Select Python Executable')),
        )
        vbox.addWidget(grp_tools)
        vbox.addStretch(1)
        self.tabs.addTab(tab, 'General && Output')

    def _build_engines_tab(self):
        tab = QWidget(self)
        vbox = QVBoxLayout(tab)

        top_form = QFormLayout()
        self.default_engine_combo = QComboBox(self)
        for eid, label in ENGINE_CHOICES:
            self.default_engine_combo.addItem(label, eid)
        top_form.addRow('Default TTS Engine:', self.default_engine_combo)
        vbox.addLayout(top_form)

        # Edge TTS
        grp_edge = QGroupBox('Edge TTS (Online, Free)', tab)
        form_edge = QFormLayout(grp_edge)
        self.edge_voice_combo = QComboBox(self)
        self.edge_voice_combo.setEditable(True)
        self.edge_voice_combo.addItems(EdgeTTSEngine.option.voices)
        form_edge.addRow('Voice:', self.edge_voice_combo)
        self.edge_speed_spin = QDoubleSpinBox(self)
        self.edge_speed_spin.setRange(0.5, 2.0)
        self.edge_speed_spin.setSingleStep(0.05)
        form_edge.addRow('Speed:', self.edge_speed_spin)
        vbox.addWidget(grp_edge)

        # Kokoro
        grp_kokoro = QGroupBox('Kokoro-82M (Offline Neural)', tab)
        form_kokoro = QFormLayout(grp_kokoro)
        self.kokoro_voice_combo = QComboBox(self)
        self.kokoro_voice_combo.setEditable(True)
        self.kokoro_voice_combo.addItems(KokoroEngine.option.voices)
        form_kokoro.addRow('Voice:', self.kokoro_voice_combo)

        row_ks = QHBoxLayout()
        self.kokoro_speed_spin = QDoubleSpinBox(self)
        self.kokoro_speed_spin.setRange(0.5, 2.0)
        self.kokoro_speed_spin.setSingleStep(0.05)
        self.kokoro_lang_edit = QLineEdit(self)
        self.kokoro_lang_edit.setPlaceholderText('en-us')
        self.kokoro_cuda_cb = QCheckBox('Use CUDA GPU (PyTorch)', self)
        row_ks.addWidget(self.kokoro_speed_spin)
        row_ks.addWidget(QLabel('Lang:', self))
        row_ks.addWidget(self.kokoro_lang_edit)
        row_ks.addWidget(self.kokoro_cuda_cb)
        form_kokoro.addRow('Speed / Lang:', row_ks)

        self.kokoro_model_edit = QLineEdit(self)
        self.kokoro_model_edit.setPlaceholderText('Optional path to kokoro-v1.0.onnx')
        form_kokoro.addRow(
            'ONNX Model:',
            self._path_row(self.kokoro_model_edit, lambda: self._browse_file(self.kokoro_model_edit, 'Select Kokoro ONNX Model', 'ONNX (*.onnx);;All Files (*)')),
        )
        self.kokoro_voices_edit = QLineEdit(self)
        self.kokoro_voices_edit.setPlaceholderText('Optional path to voices-v1.0.bin')
        form_kokoro.addRow(
            'Voices File:',
            self._path_row(self.kokoro_voices_edit, lambda: self._browse_file(self.kokoro_voices_edit, 'Select Kokoro Voices File')),
        )
        vbox.addWidget(grp_kokoro)

        # Piper
        grp_piper = QGroupBox('Piper TTS (Offline, Fast CPU)', tab)
        form_piper = QFormLayout(grp_piper)
        self.piper_binary_edit = QLineEdit(self)
        self.piper_binary_edit.setPlaceholderText('Leave blank if `piper` is on PATH')
        form_piper.addRow(
            'Piper Executable:',
            self._path_row(self.piper_binary_edit, lambda: self._browse_file(self.piper_binary_edit, 'Select Piper Executable')),
        )
        self.piper_model_edit = QLineEdit(self)
        self.piper_model_edit.setPlaceholderText('Required .onnx voice model file')
        form_piper.addRow(
            'Voice Model (.onnx):',
            self._path_row(self.piper_model_edit, lambda: self._browse_file(self.piper_model_edit, 'Select Piper ONNX Voice', 'ONNX (*.onnx);;All Files (*)')),
        )
        row_ps = QHBoxLayout()
        self.piper_speed_spin = QDoubleSpinBox(self)
        self.piper_speed_spin.setRange(0.5, 2.0)
        self.piper_speed_spin.setSingleStep(0.05)
        self.piper_speaker_edit = QLineEdit(self)
        self.piper_speaker_edit.setPlaceholderText('Optional speaker ID')
        row_ps.addWidget(self.piper_speed_spin)
        row_ps.addWidget(QLabel('Speaker ID:', self))
        row_ps.addWidget(self.piper_speaker_edit)
        form_piper.addRow('Speed:', row_ps)
        vbox.addWidget(grp_piper)

        # OpenAI-compatible
        grp_oai = QGroupBox('OpenAI-Compatible API (Local Kokoro-FastAPI / OpenAI)', tab)
        form_oai = QFormLayout(grp_oai)
        self.oai_url_edit = QLineEdit(self)
        form_oai.addRow('Base URL:', self.oai_url_edit)
        self.oai_key_edit = QLineEdit(self)
        self.oai_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.oai_key_edit.setPlaceholderText('Optional for local servers like Kokoro-FastAPI')
        form_oai.addRow('API Key:', self.oai_key_edit)
        row_om = QHBoxLayout()
        self.oai_model_edit = QLineEdit(self)
        self.oai_voice_combo = QComboBox(self)
        self.oai_voice_combo.setEditable(True)
        self.oai_voice_combo.addItems(OpenAICompatibleEngine.option.voices)
        self.oai_speed_spin = QDoubleSpinBox(self)
        self.oai_speed_spin.setRange(0.25, 4.0)
        self.oai_speed_spin.setSingleStep(0.05)
        row_om.addWidget(self.oai_model_edit, 1)
        row_om.addWidget(QLabel('Voice:', self))
        row_om.addWidget(self.oai_voice_combo, 1)
        row_om.addWidget(QLabel('Speed:', self))
        row_om.addWidget(self.oai_speed_spin)
        form_oai.addRow('Model / Voice:', row_om)
        vbox.addWidget(grp_oai)

        self.tabs.addTab(tab, 'TTS Engines')

    def _build_ereader_tab(self):
        tab = QWidget(self)
        vbox = QVBoxLayout(tab)

        grp_dev = QGroupBox('e-Reader Sideloading', tab)
        form_dev = QFormLayout(grp_dev)

        self.auto_kobo_cb = QCheckBox(
            'Automatically copy generated .mp3z files to a connected Kobo root folder',
            self,
        )
        form_dev.addRow(self.auto_kobo_cb)

        self.extra_export_edit = QLineEdit(self)
        self.extra_export_edit.setPlaceholderText('Optional folder on PocketBook, Boox, or jailbroken Kindle (Aloud)')
        form_dev.addRow(
            'Extra Export Folder:',
            self._path_row(self.extra_export_edit, lambda: self._browse_dir(self.extra_export_edit, 'Select Extra e-Reader Export Folder')),
        )
        vbox.addWidget(grp_dev)

        note = QLabel(
            '<b>e-Reader Compatibility Notes:</b><br><br>'
            '• <b>Kobo (Bluetooth models: Clara BW/Colour, Libra 2/Colour, Sage, Elipsa):</b> '
            'Supports sideloaded <code>.mp3z</code> files placed directly in the Kobo root directory. '
            'Pair your Bluetooth headphones in Kobo Settings before opening the file.<br><br>'
            '• <b>Kindle (stock firmware):</b> Amazon blocks sideloaded MP3/M4B audio on un-jailbroken Kindles '
            '(only Audible store downloads are supported). If your Kindle is jailbroken with a homebrew '
            'player like <i>Aloud</i>, select <b>.m4b</b> or <b>MP3 Folder</b>.<br><br>'
            '• <b>PocketBook / Boox / Phones / Audiobookshelf:</b> Select <b>.m4b</b> (best chapter markers & cover art) '
            'or <b>MP3 Folder</b>.',
            self,
        )
        note.setWordWrap(True)
        vbox.addWidget(note)
        vbox.addStretch(1)
        self.tabs.addTab(tab, 'e-Readers')

    @staticmethod
    def _set_combo_by_data(combo: QComboBox, value):
        idx = combo.findData(value)
        if idx >= 0:
            combo.setCurrentIndex(idx)

    def _load_values(self):
        self.output_dir_edit.setText(prefs['output_dir'])
        self._set_combo_by_data(self.format_combo, prefs['default_output_format'])
        self._set_combo_by_data(self.bitrate_combo, prefs['bitrate'])
        self._set_combo_by_data(self.channels_combo, prefs['channels'])
        self.kobo_max_mb_spin.setValue(int(prefs['kobo_max_mb']))
        self.max_chunk_spin.setValue(int(prefs['max_chunk_chars']))
        self.add_to_calibre_cb.setChecked(bool(prefs['add_to_calibre_library']))
        self.ffmpeg_edit.setText(prefs['ffmpeg_path'])
        self.python_edit.setText(prefs['external_python'])

        self._set_combo_by_data(self.default_engine_combo, prefs['default_engine'])
        self.edge_voice_combo.setCurrentText(prefs['edge_voice'])
        self.edge_speed_spin.setValue(float(prefs['edge_speed']))

        self.kokoro_voice_combo.setCurrentText(prefs['kokoro_voice'])
        self.kokoro_speed_spin.setValue(float(prefs['kokoro_speed']))
        self.kokoro_lang_edit.setText(prefs['kokoro_lang'])
        self.kokoro_cuda_cb.setChecked(bool(prefs['kokoro_cuda']))
        self.kokoro_model_edit.setText(prefs['kokoro_model_path'])
        self.kokoro_voices_edit.setText(prefs['kokoro_voices_path'])

        self.piper_binary_edit.setText(prefs['piper_binary'])
        self.piper_model_edit.setText(prefs['piper_model'])
        self.piper_speaker_edit.setText(str(prefs['piper_speaker']))
        self.piper_speed_spin.setValue(float(prefs['piper_speed']))

        self.oai_url_edit.setText(prefs['openai_base_url'])
        self.oai_key_edit.setText(prefs['openai_api_key'])
        self.oai_model_edit.setText(prefs['openai_model'])
        self.oai_voice_combo.setCurrentText(prefs['openai_voice'])
        self.oai_speed_spin.setValue(float(prefs['openai_speed']))

        self.auto_kobo_cb.setChecked(bool(prefs['auto_transfer_kobo']))
        self.extra_export_edit.setText(prefs['extra_export_dir'])

    def save_settings(self):
        prefs['output_dir'] = self.output_dir_edit.text().strip() or _default_output_dir()
        prefs['default_output_format'] = self.format_combo.currentData()
        prefs['bitrate'] = self.bitrate_combo.currentData()
        prefs['channels'] = int(self.channels_combo.currentData())
        prefs['kobo_max_mb'] = int(self.kobo_max_mb_spin.value())
        prefs['max_chunk_chars'] = int(self.max_chunk_spin.value())
        prefs['add_to_calibre_library'] = bool(self.add_to_calibre_cb.isChecked())
        prefs['ffmpeg_path'] = self.ffmpeg_edit.text().strip()
        prefs['external_python'] = self.python_edit.text().strip()

        prefs['default_engine'] = self.default_engine_combo.currentData()
        prefs['edge_voice'] = self.edge_voice_combo.currentText().strip()
        prefs['edge_speed'] = float(self.edge_speed_spin.value())

        prefs['kokoro_voice'] = self.kokoro_voice_combo.currentText().strip()
        prefs['kokoro_speed'] = float(self.kokoro_speed_spin.value())
        prefs['kokoro_lang'] = self.kokoro_lang_edit.text().strip() or 'en-us'
        prefs['kokoro_cuda'] = bool(self.kokoro_cuda_cb.isChecked())
        prefs['kokoro_model_path'] = self.kokoro_model_edit.text().strip()
        prefs['kokoro_voices_path'] = self.kokoro_voices_edit.text().strip()

        prefs['piper_binary'] = self.piper_binary_edit.text().strip()
        prefs['piper_model'] = self.piper_model_edit.text().strip()
        prefs['piper_speaker'] = self.piper_speaker_edit.text().strip()
        prefs['piper_speed'] = float(self.piper_speed_spin.value())

        prefs['openai_base_url'] = self.oai_url_edit.text().strip()
        prefs['openai_api_key'] = self.oai_key_edit.text().strip()
        prefs['openai_model'] = self.oai_model_edit.text().strip()
        prefs['openai_voice'] = self.oai_voice_combo.currentText().strip()
        prefs['openai_speed'] = float(self.oai_speed_spin.value())

        prefs['auto_transfer_kobo'] = bool(self.auto_kobo_cb.isChecked())
        prefs['extra_export_dir'] = self.extra_export_edit.text().strip()
