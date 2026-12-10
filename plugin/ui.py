"""Calibre InterfaceAction wiring toolbar button, menu, and conversion flow."""

import os
import shutil
import subprocess
import tempfile

from qt.core import QDialog, QIcon, QMenu, QPixmap, QToolButton

from calibre.gui2 import error_dialog, info_dialog
from calibre.gui2.actions import InterfaceAction

from .config import prefs, snapshot_settings
from .dialogs import (
    ConversionProgressDialog,
    ConvertAudiobookDialog,
    EngineCheckDialog,
)
from .epub_parser import parse_epub


_CREATE_NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
PREFERRED_SOURCE_FORMATS = ('EPUB', 'AZW3', 'MOBI', 'KFX', 'FB2', 'DOCX', 'RTF', 'TXT')


class AudiobookForgeAction(InterfaceAction):
    """Main toolbar action for Audiobook Forge inside Calibre."""

    name = 'Audiobook Forge'
    action_spec = (
        'Audiobook Forge',
        None,
        'Convert selected EPUB/AZW3 book into a Kobo (.mp3z) or M4B audiobook',
        None,
    )
    popup_type = QToolButton.ToolButtonPopupMode.MenuButtonPopup
    action_type = 'current'

    def genesis(self):
        icon = self._load_icon()
        if icon is not None:
            self.qaction.setIcon(icon)

        self.menu = QMenu(self.gui)
        self.menu.addAction('Convert Selected Book to Audiobook...', self.convert_selected_book)
        self.menu.addAction('Check TTS Engines & Connected e-Readers...', self.show_diagnostics)
        self.menu.addSeparator()
        self.menu.addAction('Configure Audiobook Forge...', self.show_configuration)
        self.menu.addAction('About & e-Reader Compatibility', self.show_about)

        self.qaction.setMenu(self.menu)
        self.qaction.triggered.connect(self.convert_selected_book)

    def _load_icon(self):
        try:
            icons = get_icons('images/icon.png', 'Audiobook Forge')
            if icons is not None and not icons.isNull():
                return icons
        except Exception:
            pass
        local_icon = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'images', 'icon.png')
        if os.path.isfile(local_icon):
            return QIcon(QPixmap(local_icon))
        return None

    def show_configuration(self):
        self.interface_action_base_plugin.do_user_config(self.gui)

    def show_diagnostics(self):
        dlg = EngineCheckDialog(self.gui, snapshot_settings())
        dlg.exec()

    def show_about(self):
        info_dialog(
            self.gui,
            'About Audiobook Forge',
            '<b>Audiobook Forge v1.0.0</b><br><br>'
            'Converts EPUB, AZW3, and other Calibre formats into Kobo-ready <code>.mp3z</code> '
            'archives, chaptered <code>.m4b</code> audiobooks, or numbered MP3 folders.<br><br>'
            '<b>e-Reader Notes:</b><br>'
            '• <b>Kobo (Bluetooth models):</b> Copy <code>.mp3z</code> to the Kobo root directory and '
            'pair Bluetooth headphones in Kobo Settings first.<br>'
            '• <b>Kindle:</b> Stock Kindles only play Audible downloads. Use <code>.m4b</code> or MP3 '
            'Folder on jailbroken Kindles (e.g., Aloud), PocketBook, Boox, or phone audiobook apps.',
            show=True,
        )

    def _extract_worker_script(self, tmp_dir: str) -> str:
        """Extract worker_kokoro.py from the plugin zip (or local folder) to tmp_dir."""
        dest = os.path.join(tmp_dir, 'worker_kokoro.py')
        try:
            res = self.interface_action_base_plugin.load_resources(['worker_kokoro.py'])
            data = res.get('worker_kokoro.py')
            if data:
                with open(dest, 'wb') as fh:
                    fh.write(data)
                return dest
        except Exception:
            pass
        local = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'worker_kokoro.py')
        if os.path.isfile(local):
            shutil.copy2(local, dest)
            return dest
        return ''

    def _resolve_epub_for_book(self, db, book_id: int, tmp_dir: str) -> str:
        """Return an EPUB path for book_id, converting AZW3/other formats via ebook-convert."""
        formats = [fmt.upper() for fmt in db.formats(book_id)]
        for fmt in PREFERRED_SOURCE_FORMATS:
            if fmt not in formats:
                continue
            src_path = db.format_abspath(book_id, fmt)
            if not src_path or not os.path.isfile(src_path):
                continue
            if fmt == 'EPUB':
                return src_path

            # Convert non-EPUB format (e.g. AZW3) to temporary EPUB via Calibre's ebook-convert.
            out_epub = os.path.join(tmp_dir, f'book_{book_id}.epub')
            exe = shutil.which('ebook-convert') or 'ebook-convert'
            proc = subprocess.run(
                [exe, src_path, out_epub],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                creationflags=_CREATE_NO_WINDOW,
            )
            if proc.returncode == 0 and os.path.isfile(out_epub):
                return out_epub
            err = proc.stderr.decode('utf-8', errors='replace').strip()
            raise RuntimeError(f'Failed to convert {fmt} to EPUB via ebook-convert: {err[-400:]}')

        raise RuntimeError(
            'Selected book has no supported e-book format (EPUB, AZW3, MOBI, KFX, FB2, DOCX, TXT).'
        )

    def convert_selected_book(self):
        rows = self.gui.library_view.selectionModel().selectedRows()
        if not rows:
            error_dialog(self.gui, 'No Book Selected', 'Please select a book in your Calibre library first.', show=True)
            return

        book_id = self.gui.library_view.model().id(rows[0])
        db = self.gui.current_db.new_api
        mi = db.get_metadata(book_id)

        tmp_dir = tempfile.mkdtemp(prefix='af_calibre_')
        try:
            try:
                epub_path = self._resolve_epub_for_book(db, book_id, tmp_dir)
                parsed = parse_epub(epub_path)
            except Exception as exc:
                error_dialog(self.gui, 'Cannot Read Book', str(exc), show=True)
                return

            book_meta = {
                'title': mi.title or parsed.title,
                'authors': list(mi.authors or parsed.authors),
                'description': mi.comments or parsed.description,
                'year': str(mi.pubdate.year) if getattr(mi, 'pubdate', None) else '',
            }
            cover_bytes = db.cover(book_id) or parsed.cover_bytes
            settings = snapshot_settings()
            worker_path = self._extract_worker_script(tmp_dir)
            if worker_path:
                settings['kokoro_worker_path'] = worker_path

            dlg = ConvertAudiobookDialog(self.gui, parsed, book_meta, settings)
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return

            options = dlg.build_options()
            if worker_path:
                options.engine_settings['kokoro_worker_path'] = worker_path

            prog = ConversionProgressDialog(self.gui, epub_path, options, book_meta, cover_bytes)
            if prog.exec() == QDialog.DialogCode.Accepted and prog.result is not None:
                res = prog.result
                if prefs['add_to_calibre_library']:
                    for out_path in res.output_files:
                        if os.path.isfile(out_path):
                            ext = os.path.splitext(out_path)[1].lstrip('.').upper()
                            if ext in ('M4B', 'MP3Z'):
                                db.add_format(book_id, ext, out_path, replace=True)

                summary_lines = [
                    f'Converted {res.chapters_converted} chapter(s).',
                    '',
                    'Generated output(s):',
                    *[f'• {p}' for p in res.output_files],
                ]
                if res.kobo_copied_files:
                    summary_lines.extend([
                        '',
                        'Copied to Kobo root:',
                        *[f'• {p}' for p in res.kobo_copied_files],
                        '',
                        'Tip: Eject Kobo safely, pair Bluetooth headphones in Settings, then open the MP3Z file.',
                    ])
                if res.warnings:
                    summary_lines.extend(['', 'Warnings:', *[f'• {w}' for w in res.warnings]])

                info_dialog(self.gui, 'Audiobook Forge Complete', '\n'.join(summary_lines), show=True)
            elif prog.error_message:
                error_dialog(self.gui, 'Conversion Failed', prog.error_message, show=True)
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)
