"""
Yamli Transliteration Engine for Windows.
Combines official Yamli API, Google Input Tools fallback, and an ultra-fast offline phonetic engine.
"""

from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
import re
import threading
import time
from typing import Callable, Dict, List, Optional, Tuple
import urllib.parse
import requests

from config import config
from logging_utils import get_logger

_logger = get_logger("engine")

MAX_CACHE_SIZE = 5000
FAILURE_THRESHOLD = 3
OFFLINE_BACKOFF_SECONDS = 15.0

# Multi-character phonetic rules for Arabizi / Franco-Arabic
MULTI_CHAR_RULES = [
    ("3'", "غ"),
    ("7'", "خ"),
    ("6'", "ظ"),
    ("9'", "ض"),
    ("kh", "خ"),
    ("gh", "غ"),
    ("sh", "ش"),
    ("ch", "ش"),
    ("th", "ث"),
    ("dh", "ذ"),
    ("aa", "ا"),
    ("ee", "ي"),
    ("oo", "و"),
    ("ou", "و"),
]

# Single character phonetic rules
SINGLE_CHAR_RULES = {
    "2": "ء",
    "3": "ع",
    "5": "خ",
    "6": "ط",
    "7": "ح",
    "8": "ق",
    "9": "ص",
    "a": "ا",
    "b": "ب",
    "t": "ت",
    "j": "ج",
    "d": "د",
    "r": "ر",
    "z": "ز",
    "s": "س",
    "f": "ف",
    "q": "ق",
    "k": "ك",
    "l": "ل",
    "m": "م",
    "n": "ن",
    "h": "ه",
    "w": "و",
    "y": "ي",
    "i": "ي",
    "u": "و",
    "o": "و",
    "e": "ي",
    "p": "ب",
    "v": "ف",
}

# High-frequency dictionary for zero-network instantaneous lookups
COMMON_ARABIZI = {
    "8alb": ["قلب"],
    "salam": ["سلام", "سلم", "سالم"],
    "salaam": ["سلام", "سالم"],
    "mar7aba": ["مرحبا", "مرحبة", "مرهبا"],
    "marhaba": ["مرحبا", "مرحبة", "مرهبا"],
    "mar7aban": ["مرحباً", "مرحبان", "مرحبن"],
    "marhaban": ["مرحباً", "مرحبان", "مرحبن"],
    "kifak": ["كيفك", "كفك", "كفاك"],
    "keefak": ["كيفك", "كفك", "كفاك"],
    "kifik": ["كيفكِ", "كيفك", "كفك"],
    "keefik": ["كيفكِ", "كيفك", "كفك"],
    "chokran": ["شكراً", "شكرن", "شكر"],
    "shukran": ["شكراً", "شكرن", "شكر"],
    "choukran": ["شكراً", "شكرن", "شكر"],
    "7abibi": ["حبيبي", "حبيب", "حببي"],
    "habibi": ["حبيبي", "حبيب", "حببي"],
    "7abibti": ["حبيبتي", "حبيبة"],
    "3arab": ["عرب", "عراب", "عارب"],
    "arabi": ["عربي", "عرب"],
    "3arabi": ["عربي", "عرب"],
    "yalla": ["يلا", "يللا"],
    "inshallah": ["إن شاء الله", "ان شاء الله", "انشالله"],
    "inchallah": ["إن شاء الله", "ان شاء الله", "انشالله"],
    "alhamdulillah": ["الحمد لله", "الحمدالله"],
    "elhamdulillah": ["الحمد لله", "الحمدالله"],
    "tamam": ["تمام", "تمم"],
    "5alas": ["خلص", "خلاص", "خالص"],
    "khalas": ["خلص", "خلاص", "خالص"],
    "la": ["لا", "لأ"],
    "la2": ["لأ", "لا"],
    "na3am": ["نعم"],
    "ah": ["آه", "أه", "اه"],
    "eh": ["إيه", "ايه"],
    "aywa": ["أيوه", "ايوه"],
    "ahlan": ["أهلاً", "اهلا", "اهلن"],
    "2ahlan": ["أهلاً", "اهلا", "اهلن"],
    "sba7": ["صباح", "صبح"],
    "sabah": ["صباح", "صبح"],
    "5ir": ["خير"],
    "kheir": ["خير"],
    "masa2": ["مساء", "مسا"],
    "masa": ["مساء", "مسا"],
    "el": ["ال"],
    "al": ["ال"],
    "ktir": ["كتير", "كثير"],
    "ktheer": ["كثير", "كتير"],
    "ktire": ["كتيرة", "كثيرة"],
    "bhebbak": ["بحبك"],
    "bhebbik": ["بحبكِ", "بحبك"],
    "ba7ebak": ["بحبك"],
    "shu": ["شو"],
    "chou": ["شو"],
    "wein": ["وين"],
    "wayn": ["وين"],
    "fen": ["فين"],
    "leih": ["ليه"],
    "lesh": ["ليش"],
    "mish": ["مش"],
    "mesh": ["مش"],
    "akid": ["أكيد", "اكيد"],
    "tab3an": ["طبعاً", "طبعا"],
    "mabrouk": ["مبروك", "مبارك"],
    "alf": ["ألف", "الف"],
    "3afwan": ["عفواً", "عفوا"],
    "afwan": ["عفواً", "عفوا"],
    "sho": ["شو"],
    "ya": ["يا"],
    "rab": ["رب", "يارب"],
    "allah": ["الله"],
    "min": ["من", "مين"],
    "meen": ["مين", "من"],
    "feen": ["فين"],
    "enta": ["أنت", "انتا", "انت"],
    "enti": ["أنتِ", "انتي", "انت"],
    "ana": ["أنا", "انا"],
    "ehna": ["إحنا", "احنا"],
    "ne7na": ["نحنا", "نحن"],
}

_TOKEN_REGEX = re.compile(
    r"(?:https?://|www\.)[^\s<]+|(?<![\w.+-])[\w.+-]+@[\w.-]+|[a-z0-9][a-z0-9'’]*|\s+|.",
    re.IGNORECASE | re.ASCII,
)
_TRANSLITERABLE_REGEX = re.compile(r"^([a-zA-Z][a-zA-Z0-9'’]*|[0-9]+[a-zA-Z][a-zA-Z0-9'’]*)$")


class YamliEngine:
    def __init__(self, max_cache_size: int = MAX_CACHE_SIZE):
        self.server_build = "5515"
        self.max_cache_size = max_cache_size
        self.cache: OrderedDict[Tuple[str, str], List[str]] = OrderedDict()
        self._thread_local = threading.local()
        self._sessions: List[requests.Session] = []
        self._lock = threading.Lock()
        self._executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="yamli-net")
        self._consecutive_failures = 0
        self._offline_until = 0.0

    def _get_session(self) -> requests.Session:
        session = getattr(self._thread_local, "session", None)
        if session is None:
            session = requests.Session()
            session.headers.update({
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                ),
                "Referer": "https://www.yamli.com/clavier-arabe/",
                "Accept": "*/*",
            })
            self._thread_local.session = session
            with self._lock:
                self._sessions.append(session)
        return session

    def _cache_get(self, provider: str, word: str) -> Optional[List[str]]:
        key = (provider, word)
        with self._lock:
            val = self.cache.get(key)
            if val is not None:
                self.cache.move_to_end(key)
                return list(val)
        return None

    def _cache_set(self, provider: str, word: str, candidates: List[str]) -> None:
        key = (provider, word)
        with self._lock:
            self.cache[key] = list(candidates)
            self.cache.move_to_end(key)
            while len(self.cache) > self.max_cache_size:
                self.cache.popitem(last=False)

    def _record_network_success(self) -> None:
        with self._lock:
            self._consecutive_failures = 0
            self._offline_until = 0.0

    def _record_network_failure(self) -> None:
        with self._lock:
            self._consecutive_failures += 1
            if self._consecutive_failures >= FAILURE_THRESHOLD:
                self._offline_until = time.monotonic() + OFFLINE_BACKOFF_SECONDS

    def _is_circuit_open(self) -> bool:
        with self._lock:
            return time.monotonic() < self._offline_until

    def is_online(self) -> bool:
        provider = config.get("preferred_provider", "offline")
        if provider == "offline":
            return False
        return not self._is_circuit_open()

    def instant_transliterate(self, word: str) -> List[str]:
        """
        Zero-latency transliteration using local dictionary & phonetic rules.
        Guarantees a candidate is available immediately as the user types.
        """
        w = word.strip().lower()
        if not w:
            return []

        provider = config.get("preferred_provider", "offline")
        cached = self._cache_get(provider, w)
        if cached is not None:
            return cached

        if w in COMMON_ARABIZI:
            return list(COMMON_ARABIZI[w])

        text = w
        for latin, ar in MULTI_CHAR_RULES:
            text = text.replace(latin, ar)
        res = "".join(SINGLE_CHAR_RULES.get(c, c) for c in text)
        return [res] if res else [word]

    def transliterate(self, word: str, preferred_provider: Optional[str] = None) -> List[str]:
        """
        Full transliteration query respecting configured provider:
        1. Bounded LRU cache keyed by (provider, word)
        2. Configured online provider (with fallback) unless offline or circuit-broken
        3. Offline phonetic engine
        """
        w = word.strip().lower()
        if not w:
            return []

        provider = preferred_provider or config.get("preferred_provider", "offline")
        cached = self._cache_get(provider, w)
        if cached is not None:
            return cached

        if provider == "offline":
            candidates = self.instant_transliterate(w)
            if candidates:
                self._cache_set(provider, w, candidates)
            return candidates

        candidates: List[str] = []
        if not self._is_circuit_open():
            if provider == "google":
                candidates = self._query_google(w)
                if not candidates:
                    candidates = self._query_yamli(w)
            else:
                candidates = self._query_yamli(w)
                if not candidates:
                    candidates = self._query_google(w)

            if candidates:
                self._record_network_success()
                self._cache_set(provider, w, candidates)
                return candidates

            self._record_network_failure()

        return self.instant_transliterate(w)

    def transliterate_async(
        self,
        word: str,
        callback: Callable[[str, List[str]], None],
        preferred_provider: Optional[str] = None,
    ):
        """
        Runs transliteration on a bounded thread pool so UI typing is never blocked.
        Calls callback(word, candidates) when complete.
        """
        provider = preferred_provider or config.get("preferred_provider", "offline")
        if provider == "offline":
            return

        def worker():
            results = self.transliterate(word, provider)
            try:
                callback(word, results)
            except Exception as e:
                _logger.warning("Engine worker error: %s", e)

        try:
            self._executor.submit(worker)
        except RuntimeError:
            pass

    def _query_yamli(self, word: str, _retry: int = 0) -> List[str]:
        """Queries official Yamli API with bounded single retry on staleClient."""
        with self._lock:
            build = self.server_build
        url = (
            f"https://api.yamli.com/transliterate.ashx?"
            f"word={urllib.parse.quote(word)}&account_id=000006&tool=api"
            f"&prot=https%3A&hostname=www.yamli.com&path=%2Fclavier-arabe%2F&build={build}"
        )
        try:
            resp = self._get_session().get(url, timeout=1.8)
            if resp.status_code == 200:
                data = resp.json()
                if _retry < 1 and data.get("staleClient") and data.get("serverBuild"):
                    with self._lock:
                        self.server_build = str(data["serverBuild"])
                    return self._query_yamli(word, _retry=_retry + 1)

                raw_r = data.get("r", "")
                if raw_r:
                    return [item.split("/")[0] for item in raw_r.split("|") if item]
        except Exception:
            pass
        return []

    def _query_google(self, word: str) -> List[str]:
        """Queries Google Input Tools Arabic transliteration endpoint."""
        url = (
            f"https://inputtools.google.com/request?text={urllib.parse.quote(word)}"
            "&itc=ar-t-i0-und&num=5&cp=0&cs=1&ie=utf-8&oe=utf-8&app=test"
        )
        try:
            resp = self._get_session().get(url, timeout=1.8)
            if resp.status_code == 200:
                data = resp.json()
                if data and len(data) > 1 and data[1] and len(data[1][0]) > 1:
                    return data[1][0][1]
        except Exception:
            pass
        return []

    def transliterate_text_block(
        self, text: str, preferred_provider: Optional[str] = None
    ) -> str:
        """
        Batch transliteration for full text blocks, preserving URLs, numbers, and punctuation.
        Resolves unique uncached tokens in parallel via the bounded executor.
        """
        if not text:
            return ""

        tokens = _TOKEN_REGEX.findall(text)
        if not tokens:
            return text

        provider = preferred_provider or config.get("preferred_provider", "offline")
        unique_words = []
        seen = set()
        for token in tokens:
            if _TRANSLITERABLE_REGEX.match(token):
                key = token.lower()
                if key not in seen:
                    seen.add(key)
                    unique_words.append(token)

        resolved: Dict[str, str] = {}
        if provider == "offline" or self._is_circuit_open() or len(unique_words) <= 1:
            for tok in unique_words:
                cands = self.transliterate(tok, provider)
                resolved[tok.lower()] = cands[0] if cands else tok
        else:
            futures = {
                tok.lower(): self._executor.submit(self.transliterate, tok, provider)
                for tok in unique_words
            }
            for key, fut in futures.items():
                try:
                    cands = fut.result(timeout=4.0)
                    resolved[key] = cands[0] if cands else key
                except Exception:
                    cands = self.instant_transliterate(key)
                    resolved[key] = cands[0] if cands else key

        return "".join(
            resolved.get(token.lower(), token) if _TRANSLITERABLE_REGEX.match(token) else token
            for token in tokens
        )

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)
        with self._lock:
            sessions = list(self._sessions)
            self._sessions.clear()
        for session in sessions:
            try:
                session.close()
            except Exception:
                pass
