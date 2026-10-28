"""
Yamli Transliteration Engine for Windows.
Combines official Yamli API, Google Input Tools fallback, and an ultra-fast offline phonetic engine.
"""

import urllib.parse
import re
import threading
from typing import List, Callable, Optional, Dict
import requests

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
    "ne7na": ["نحنا", "نحن"]
}

class YamliEngine:
    def __init__(self):
        self.server_build = "5515"
        self.cache: Dict[str, List[str]] = {}
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": "https://www.yamli.com/clavier-arabe/",
            "Accept": "*/*"
        })
        self._lock = threading.Lock()

    def instant_transliterate(self, word: str) -> List[str]:
        """
        Ultra-fast zero-latency (0.001ms) transliteration using local dictionary & phonetic rules.
        Guarantees that a candidate is always available immediately as the user types.
        """
        w = word.strip().lower()
        if not w:
            return []
        
        # Check in-memory cache first
        with self._lock:
            if w in self.cache:
                return list(self.cache[w])

        # Check common phrases table
        if w in COMMON_ARABIZI:
            return list(COMMON_ARABIZI[w])

        # Apply phonetic rules
        text = w
        for latin, ar in MULTI_CHAR_RULES:
            text = text.replace(latin, ar)
        res = ""
        for c in text:
            res += SINGLE_CHAR_RULES.get(c, c)
        return [res] if res else [word]

    def transliterate(self, word: str, preferred_provider: str = "yamli") -> List[str]:
        """
        Full transliteration query:
        1. Memory cache
        2. Yamli API
        3. Google Input Tools fallback
        4. Offline phonetic engine
        """
        w = word.strip().lower()
        if not w:
            return []

        with self._lock:
            if w in self.cache:
                return list(self.cache[w])

        candidates = []

        if preferred_provider == "yamli":
            candidates = self._query_yamli(w)
            if not candidates:
                candidates = self._query_google(w)
        elif preferred_provider == "google":
            candidates = self._query_google(w)
            if not candidates:
                candidates = self._query_yamli(w)
        else:
            # Offline
            candidates = self.instant_transliterate(w)

        if not candidates:
            candidates = self.instant_transliterate(w)

        if candidates:
            with self._lock:
                self.cache[w] = list(candidates)

        return candidates

    def transliterate_async(self, word: str, callback: Callable[[str, List[str]], None], preferred_provider: str = "yamli"):
        """
        Runs the transliteration in a daemon background thread so UI typing is never blocked.
        Calls callback(word, candidates) when complete.
        """
        def worker():
            results = self.transliterate(word, preferred_provider)
            try:
                callback(word, results)
            except Exception as e:
                print(f"[Engine Worker Error]: {e}")

        t = threading.Thread(target=worker, daemon=True)
        t.start()

    def _query_yamli(self, word: str) -> List[str]:
        """Queries official Yamli API with auto-recovery on staleClient."""
        url = (
            f"https://api.yamli.com/transliterate.ashx?"
            f"word={urllib.parse.quote(word)}&account_id=000006&tool=api"
            f"&prot=https%3A&hostname=www.yamli.com&path=%2Fclavier-arabe%2F&build={self.server_build}"
        )
        try:
            resp = self.session.get(url, timeout=1.8)
            if resp.status_code == 200:
                data = resp.json()
                # Check for stale client build update
                if data.get("staleClient") and data.get("serverBuild"):
                    self.server_build = str(data["serverBuild"])
                    # Retry once with updated build
                    return self._query_yamli(word)
                
                raw_r = data.get("r", "")
                if raw_r:
                    items = [item.split("/")[0] for item in raw_r.split("|") if item]
                    return items
        except Exception:
            pass
        return []

    def _query_google(self, word: str) -> List[str]:
        """Queries Google Input Tools Arabic transliteration endpoint."""
        url = f"https://inputtools.google.com/request?text={urllib.parse.quote(word)}&itc=ar-t-i0-und&num=5&cp=0&cs=1&ie=utf-8&oe=utf-8&app=test"
        try:
            resp = self.session.get(url, timeout=1.8)
            if resp.status_code == 200:
                data = resp.json()
                if data and len(data) > 1 and data[1] and len(data[1][0]) > 1:
                    return data[1][0][1]
        except Exception:
            pass
        return []

    def transliterate_text_block(self, text: str) -> str:
        """
        Batch transliteration for full text blocks, preserving URLs, numbers, and punctuation.
        """
        if not text:
            return ""

        token_regex = re.compile(r'(https?://[^\s<]+|\b\d+\b|[a-zA-Z][a-zA-Z0-9\'’]*|[0-9]+[a-zA-Z][a-zA-Z0-9\'’]*|\s+|[^\s\w]+)')
        tokens = token_regex.findall(text)
        if not tokens:
            return text

        result = []
        for token in tokens:
            if re.match(r'^([a-zA-Z][a-zA-Z0-9\'’]*|[0-9]+[a-zA-Z][a-zA-Z0-9\'’]*)$', token):
                cands = self.transliterate(token)
                result.append(cands[0] if cands else token)
            else:
                result.append(token)

        return "".join(result)

# Global engine singleton
engine = YamliEngine()
