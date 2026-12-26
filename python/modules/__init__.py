"""DrCode Shorts Studio modules."""
__version__ = "2.1.0"
__author__ = "Dr Code"

from .config_manager import ConfigManager
from .gemini_handler import GeminiHandler
from .tts_handler import TTSHandler
from .pexels_handler import PexelsHandler
from .video_maker import VideoMaker
from .pipeline import produce_short

__all__ = ["ConfigManager", "GeminiHandler", "TTSHandler",
           "PexelsHandler", "VideoMaker", "produce_short"]
