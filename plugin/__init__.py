"""Calibre Interface Action plugin entry point for Audiobook Forge."""

try:
    from calibre.customize import InterfaceActionBase
except ImportError:  # Allow importing pure-Python submodules outside Calibre for tests.
    InterfaceActionBase = object


class AudiobookForgePlugin(InterfaceActionBase):
    """Register the Audiobook Forge toolbar action and preferences widget."""

    name = 'Audiobook Forge'
    description = (
        'Convert EPUB, AZW3, and other e-books into Kobo (.mp3z), standard (.m4b), '
        'or MP3 folder audiobooks using pluggable TTS engines (Kokoro, Edge TTS, '
        'Piper, OpenAI-compatible).'
    )
    supported_platforms = ['windows', 'osx', 'linux']
    author = 'Alben Cheung'
    version = (1, 0, 0)
    minimum_calibre_version = (6, 0, 0)
    actual_plugin = 'calibre_plugins.audiobook_forge.ui:AudiobookForgeAction'

    def is_customizable(self):
        return True

    def config_widget(self):
        from .config import ConfigWidget
        return ConfigWidget()

    def save_settings(self, config_widget):
        config_widget.save_settings()
