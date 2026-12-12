import argparse
import asyncio
from collections import deque
import csv
import ctypes
from ctypes import wintypes
import difflib
from functools import lru_cache
import hashlib
import io
import json
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import uuid
import webbrowser
import winreg
import zipfile

import sounddevice as sd
from vosk import KaldiRecognizer, Model, SetLogLevel

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "atajos.json"
LOG_PATH = BASE_DIR / "jarvis.log"
CACHE_VOZ_DIR = BASE_DIR / "cache_voz"
MODELS_DIR = BASE_DIR / "modelos"
MODEL_NAME = "vosk-model-small-es-0.42"
MODEL_URL = f"https://alphacephei.com/vosk/models/{MODEL_NAME}.zip"
SAMPLE_RATE = 16000
REINDEX_INTERVAL_SEC = 300.0
LOG_MAX_LINES = 200
CACHE_VOZ_MAX_ARCHIVOS = 200
MCI_ALIAS_VOZ = "jarvis_voz"

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

VERBOS_NAVEGACION = {"anda", "andate", "ve", "vete", "ir", "cambia", "pasa", "llevame", "muestra", "entra", "entrar"}
VERBOS_ABRIR = {
    "abre", "abreme", "abrir", "habre", "habreme", "abres", "abrela", "abrelo",
    "inicia", "ejecuta", "pon", "lanza", "reabre", "reabrir", "vuelve",
} | VERBOS_NAVEGACION
VERBOS_BUSCAR = {"busca", "buscame", "buscar", "googlear", "googlea"}
VERBOS_ENERGIA = {
    "apaga", "apagar", "apagame", "reinicia", "reiniciar", "reiniciame", "reinicie",
    "suspende", "suspender", "suspendeme", "cancela", "cancelar", "deten",
}
VERBOS_CERRAR = {
    "cierra", "cierrame", "cerrar", "cierrala", "cierralo",
    "sierra", "sierrame", "sierras", "sierrala", "sierralo",
    "quita", "termina", "mata",
}
VERBOS_VOLUMEN = {
    "pon", "ponme", "ponle", "pone", "ponlo", "sube", "subele", "subo",
    "baja", "bajale", "aumenta", "incrementa", "reduce", "disminuye",
    "volumen", "sonido", "audio", "silencia", "silencio", "mute", "mutea",
    "activa", "desactiva", "desmutea", "ajusta", "deja", "dejalo",
    "cambia", "fija", "coloca",
}
VERBOS_MENSAJERIA = {
    "escribe", "escribir", "escribeme", "escribele", "dicta", "dictar",
    "manda", "mandar", "mandale", "envia", "enviar", "enviale",
    "presiona", "pulsa", "borra", "borrar", "dile", "di",
}
VERBOS_COMANDO = (
    VERBOS_ABRIR | VERBOS_BUSCAR | VERBOS_ENERGIA | VERBOS_CERRAR | VERBOS_VOLUMEN | VERBOS_MENSAJERIA
)

VARIANTES_ACTIVACION = {
    "jarvis", "yarvis", "yaris", "llaves", "jabis", "javis", "javi",
    "harvis", "garvis", "charvis", "jarvi", "arvis", "davis", "jardis",
    "yaravi", "harvey", "derbis",
}
VARIANTES_ACTIVACION_DOBLES = {("ya", "ves"), ("ya", "bis")}

PALABRAS_RELLENO_INICIAL = {
    "el", "la", "los", "las", "un", "una", "mi", "mis", "de", "del", "al",
    "hacia", "para", "hasta",
    "aplicacion", "programa", "app", "juego", "carpeta", "directorio", "folder",
    "ventana", "pestana", "archivo",
}
RELLENO_PRE_VERBO = {"en", "el", "la", "a", "por", "favor", "oye"}
FRASES_NUEVA_VENTANA = ("otra ventana", "nueva ventana", "de nuevo", "otra", "otro")

LETRAS_DISCO_ES = {
    "a": ["a"], "b": ["b", "be"], "c": ["c", "ce", "se"], "d": ["d", "de"],
    "e": ["e"], "f": ["f", "efe"], "g": ["g", "ge"], "h": ["h", "hache"],
    "i": ["i"], "j": ["j", "jota"], "k": ["k", "ka"], "l": ["l", "ele"],
    "m": ["m", "eme"], "n": ["n", "ene"], "o": ["o"], "p": ["p", "pe"],
    "q": ["q", "cu"], "r": ["r", "erre"], "s": ["s", "ese"], "t": ["t", "te"],
    "u": ["u"], "v": ["v", "uve", "ve"], "w": ["w", "doble ve"],
    "x": ["x", "equis"], "y": ["y", "ye"], "z": ["z", "zeta", "seta"],
}

NAVEGADORES_VENTANA = {"opera.exe", "chrome.exe", "msedge.exe", "brave.exe", "firefox.exe"}
CARPETAS_IGNORAR_DISCO = {
    "windows", "$recycle.bin", "system volume information", "programdata",
    "node_modules", "__pycache__", ".git", ".venv", "venv", "recovery",
}

PROCESOS_PROTEGIDOS = {
    "explorer.exe", "svchost.exe", "dwm.exe", "csrss.exe", "winlogon.exe",
    "lsass.exe", "smss.exe", "services.exe", "system", "asistentevoz.exe",
    "pythonw.exe", "python.exe", "antigravity.exe",
}

EQUIVALENCIAS_FONETICAS = {
    "google": "google chrome",
    "gogle": "google chrome",
    "gugle": "google chrome",
    "gugel": "google chrome",
    "gugol": "google chrome",
    "google chrome": "google chrome",
    "gogle crome": "google chrome",
    "gugel crom": "google chrome",
    "navegador google": "google chrome",
    "chrome": "google chrome",
    "crom": "google chrome",
    "crome": "google chrome",
    "croma": "google chrome",
    "cromo": "google chrome",
    "gold crown": "google chrome",
    "gol crown": "google chrome",
    "crown": "google chrome",
    "gould": "google chrome",
    "would": "google chrome",
    "gula": "google chrome",
    "brave": "brave",
    "breiv": "brave",
    "github": "github",
    "git hub": "github",
    "hija": "github",
    "gija": "github",
    "guija": "github",
    "yija": "github",
    "opera equis": "opera gx",
    "operas equis": "opera gx",
    "opera x": "opera gx",
    "operas ellis": "opera gx",
    "opera ellis": "opera gx",
    "steam": "steam",
    "estim": "steam",
    "estin": "steam",
    "es team": "steam",
    "es tin": "steam",
    "este in": "steam",
    "stin": "steam",
    "stim": "steam",
    "minecraft": "minecraft launcher",
    "minecraft launcher": "minecraft launcher",
    "maincraft": "minecraft launcher",
    "maincraf": "minecraft launcher",
    "main craft": "minecraft launcher",
    "main crack": "minecraft launcher",
    "main kraft": "minecraft launcher",
    "micro": "minecraft launcher",
    "may craft": "minecraft launcher",
    "my craft": "minecraft launcher",
    "man craft": "minecraft launcher",
    "man craf": "minecraft launcher",
    "maicra": "minecraft launcher",
    "maikra": "minecraft launcher",
    "maicraf": "minecraft launcher",
    "micra": "minecraft launcher",
    "micro craft": "minecraft launcher",
    "lancher": "minecraft launcher",
    "minecraft lancher": "minecraft launcher",
    "minecraft louncher": "minecraft launcher",
    "lancher de minecraft": "minecraft launcher",
    "launcher de minecraft": "minecraft launcher",
    "lanzador de minecraft": "minecraft launcher",
    "riot": "riot client",
    "riot client": "riot client",
    "rio client": "riot client",
    "rio cliente": "riot client",
    "rayo client": "riot client",
    "rayo cliente": "riot client",
    "cliente riot": "riot client",
    "cliente de riot": "riot client",
    "discor": "discord",
    "discort": "discord",
    "dc": "discord",
    "de ce": "discord",
    "whatsapp": "whatsapp",
    "wsp": "whatsapp",
    "wasap": "whatsapp",
    "guasap": "whatsapp",
    "whats": "whatsapp",
    "guasa": "whatsapp",
    "instagram": "instagram",
    "ig": "instagram",
    "insta": "instagram",
    "i ge": "instagram",
    "spotifai": "spotify",
    "espotifai": "spotify",
    "espoti": "spotify",
    "visual": "visual studio code",
    "cod": "visual studio code",
    "vs code": "visual studio code",
    "visual code": "visual studio code",
    "bloc": "bloc de notas",
    "notas": "bloc de notas",
    "bloc notas": "bloc de notas",
    "calc": "calculadora",
    "descarga": "descargas",
    "downloads": "descargas",
    "documents": "documentos",
    "pictures": "imagenes",
    "galeria": "imagenes",
    "desktop": "escritorio",
    "games": "juegos",
    "archivos": "explorador",
    "este equipo": "explorador",
    "este dispositivo": "explorador",
    "mi pc": "explorador",
    "explorador archivos": "explorador",
    "appdata": "appdata",
    "app data": "appdata",
    "a pepe data": "appdata",
    "pepe data": "appdata",
    "a pepe nata": "appdata",
    "pepe nata": "appdata",
    "apdata": "appdata",
    "ave vedada": "appdata",
    "nave vedada": "appdata",
    "la brevedad": "appdata",
    "appdata local": "appdata local",
    "local appdata": "appdata local",
    "a pepe data local": "appdata local",
    "antigravedad": "antigravity",
    "valorant": "valorant",
    "valoran": "valorant",
    "baloran": "valorant",
    "balorant": "valorant",
    "fornite": "fortnite",
    "fornai": "fortnite",
    "fonai": "fortnite",
    "among us": "among us",
    "amongas": "among us",
    "amon gas": "among us",
    "a mon gas": "among us",
    "a mangas": "among us",
    "a manga": "among us",
    "mangas": "among us",
    "mon gas": "among us",
    "amongo": "among us",
    "amongos": "among us",
    "amigos us": "among us",
    "left 4 dead 2": "left 4 dead 2",
    "left for dead 2": "left 4 dead 2",
    "left for dead dos": "left 4 dead 2",
    "left for dead": "left 4 dead 2",
    "les for des dos": "left 4 dead 2",
    "les for dead dos": "left 4 dead 2",
    "lef for ded dos": "left 4 dead 2",
    "le for de dos": "left 4 dead 2",
    "let for dead dos": "left 4 dead 2",
    "desk for desk dos": "left 4 dead 2",
    "left cuatro dead dos": "left 4 dead 2",
    "l4d2": "left 4 dead 2",
    "hollow knight": "hollow knight",
    "jolo nait": "hollow knight",
    "holo nait": "hollow knight",
    "columna it": "hollow knight",
    "joven online": "hollow knight",
    "olor": "hollow knight",
    "holo": "hollow knight",
    "holow": "hollow knight",
    "scritchy scratchy": "scritchy scratchy",
    "escrito scratch": "scritchy scratchy",
    "escrito escrache": "scritchy scratchy",
    "escrito cracks": "scritchy scratchy",
    "escrito y scripts escrache": "scritchy scratchy",
    "silksong": "hollow knight silksong",
    "silk song": "hollow knight silksong",
    "sil son": "hollow knight silksong",
    "silson": "hollow knight silksong",
    "terraria": "terraria",
    "undertale": "undertale",
    "andertail": "undertale",
    "anderteil": "undertale",
    "the forest": "the forest",
    "de forest": "the forest",
    "forest": "the forest",
    "isaac": "the binding of isaac rebirth",
    "aisac": "the binding of isaac rebirth",
    "binding of isaac": "the binding of isaac rebirth",
    "slime rancher": "slime rancher",
    "eslaim": "slime rancher",
    "slime": "slime rancher",
    "wallpaper engine": "wallpaper engine",
    "wallpaper": "wallpaper engine",
    "wolpeiper": "wallpaper engine",
    "obs studio": "obs studio",
    "obs": "obs studio",
    "o be ese": "obs studio",
    "repo": "r e p o",
    "r e p o": "r e p o",
    "borderlands": "borderlands 2",
    "borderlands dos": "borderlands 2",
    "buckshot": "buckshot roulette",
    "buckshot roulette": "buckshot roulette",
    "cult of the lamb": "cult of the lamb",
}

PROCESOS_CONOCIDOS = {
    "google chrome": "chrome.exe",
    "chrome": "chrome.exe",
    "opera gx": "opera.exe",
    "navegador opera gx": "opera.exe",
    "opera": "opera.exe",
    "brave": "brave.exe",
    "navegador brave": "brave.exe",
    "breiv": "brave.exe",
    "microsoft edge": "msedge.exe",
    "edge": "msedge.exe",
    "visual studio code": "Code.exe",
    "code": "Code.exe",
    "steam": "steam.exe",
    "minecraft launcher": "Minecraft.exe",
    "minecraft": "Minecraft.exe",
    "calculadora": "CalculatorApp.exe",
    "bloc de notas": "Notepad.exe",
    "explorador": "explorer.exe",
    "explorador de archivos": "explorer.exe",
    "discord": "Discord.exe",
    "spotify": "Spotify.exe",
    "antigravity": "Antigravity.exe",
    "arduino ide": "Arduino IDE.exe",
    "dbeaver": "dbeaver.exe",
    "terminal": "WindowsTerminal.exe",
    "paint": "mspaint.exe",
    "microsoft store": "WinStore.App.exe",
    "xbox": "XboxPcApp.exe",
    "epic games launcher": "EpicGamesLauncher.exe",
    "cliente de riot": "RiotClientServices.exe",
    "riot client": "RiotClientServices.exe",
    "valorant": "VALORANT-Win64-Shipping.exe",
    "obs studio": "obs64.exe",
    "wallpaper engine": "wallpaper64.exe",
    "administrador de tareas": "Taskmgr.exe",
}

PALABRAS_IGNORAR_INDEX = (
    "uninstall", "desinstalar", "readme", "license", "manual", "help", "ayuda",
    "faq", "release notes", "novedades", "documentation", "localization",
    "crashreporter", "notification_helper", "installer", "elevate", "updater",
    "autoupdate", "browser_assistant",
)

UNIDADES_ES = {
    "cero": 0, "uno": 1, "una": 1, "un": 1, "dos": 2, "tres": 3, "cuatro": 4,
    "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "nueve": 9,
    "diez": 10, "once": 11, "doce": 12, "trece": 13, "catorce": 14, "quince": 15,
    "dieciseis": 16, "diecisiete": 17, "dieciocho": 18, "diecinueve": 19,
    "veinte": 20, "veintiuno": 21, "veintiun": 21, "veintidos": 22,
    "veintitres": 23, "veinticuatro": 24, "veinticinco": 25, "veintiseis": 26,
    "veintisiete": 27, "veintiocho": 28, "veintinueve": 29,
}
DECENAS_ES = {
    "treinta": 30, "cuarenta": 40, "cincuenta": 50,
    "sesenta": 60, "setenta": 70, "ochenta": 80, "noventa": 90,
}


_RE_NO_WORD = re.compile(r"[\W_]+")
_RE_REP_CHAR = re.compile(r"(.)\1+")
_RE_DIGITS_ES = re.compile(r"\b(\d{1,3})\b")
_RE_SEP_TITULO = re.compile(r"\s[-|]\s")
_RE_NO_DIGITS = re.compile(r"[^\d+]")
_RE_YT_CANAL_HTML = re.compile(r"(/@[A-Za-z0-9_.-]+|/channel/UC[A-Za-z0-9_-]+)")


def configurar_salida_utf8():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def habilitar_dpi_aware() -> None:
    """Activa consciencia de DPI en Windows para alinear GetWindowRect, UIA y SetCursorPos."""
    try:
        user32 = ctypes.windll.user32
        if hasattr(user32, "SetProcessDPIAware"):
            user32.SetProcessDPIAware()
    except Exception:
        pass


def normalizar(texto: str) -> str:
    texto = texto.strip().lower()
    texto = "".join(
        c for c in unicodedata.normalize("NFD", texto)
        if unicodedata.category(c) != "Mn"
    )
    texto = _RE_NO_WORD.sub(" ", texto)
    return " ".join(texto.split())


@lru_cache(maxsize=4096)
def normalizar_fonetica(texto: str) -> str:
    t = normalizar(texto)
    reemplazos = (
        ("ph", "f"), ("qu", "k"), ("ce", "se"), ("ci", "si"),
        ("ll", "y"), ("sh", "ch"), ("v", "b"), ("z", "s"),
        ("w", "u"), ("h", ""),
    )
    for origen, destino in reemplazos:
        t = t.replace(origen, destino)
    t = _RE_REP_CHAR.sub(r"\1", t)
    return t.strip()


def asegurar_modelo() -> Path:
    model_path = MODELS_DIR / MODEL_NAME
    if model_path.exists():
        return model_path

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    zip_path = MODELS_DIR / f"{MODEL_NAME}.zip"

    urllib.request.urlretrieve(MODEL_URL, zip_path)
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(MODELS_DIR)
    zip_path.unlink(missing_ok=True)

    if not model_path.exists():
        raise RuntimeError(f"No se encontró la carpeta del modelo en {model_path}")
    return model_path


def parsear_numero_espanol(texto: str) -> int | None:
    """Convierte dígitos o números en español (0..100 y frases coloquiales) a entero."""
    t = normalizar(texto)
    if not t:
        return None

    for sufijo in ("por ciento", "porciento"):
        t = t.replace(sufijo, " ")
    t = " ".join(t.split())

    if any(k in t for k in ("al maximo", "maximo", "al tope", "tope", "cien", "ciento")):
        return 100
    if any(k in t for k in ("al minimo", "minimo")):
        return 5
    if any(k in t for k in ("a la mitad", "mitad", "medio")):
        return 50

    m = _RE_DIGITS_ES.search(t)
    if m:
        return max(0, min(100, int(m.group(1))))

    tokens = [tok for tok in t.split() if tok not in {"al", "a", "en", "el", "de"}]
    if not tokens:
        return None

    if len(tokens) == 1:
        tok = tokens[0]
        if tok in UNIDADES_ES:
            return UNIDADES_ES[tok]
        if tok in DECENAS_ES:
            return DECENAS_ES[tok]

    if len(tokens) == 3 and tokens[1] == "y":
        base = DECENAS_ES.get(tokens[0])
        if base is None and tokens[0] in ("diez", "veinte"):
            base = 10 if tokens[0] == "diez" else 20
        uni = UNIDADES_ES.get(tokens[2])
        if base is not None and uni is not None and 1 <= uni <= 9:
            return max(0, min(100, base + uni))

    for tok in tokens:
        if tok in UNIDADES_ES:
            return UNIDADES_ES[tok]
        if tok in DECENAS_ES:
            return DECENAS_ES[tok]
    return None


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    @classmethod
    def from_str(cls, value: str) -> "_GUID":
        g = cls()
        ctypes.memmove(ctypes.byref(g), uuid.UUID(value).bytes_le, 16)
        return g


_CLSID_MM_DEVICE_ENUMERATOR = _GUID.from_str("{BCDE0395-E52F-467C-8E3D-C4579291692E}")
_IID_IMM_DEVICE_ENUMERATOR = _GUID.from_str("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
_IID_IAUDIO_ENDPOINT_VOLUME = _GUID.from_str("{5CDF2C82-841E-4546-9722-0CF74078229A}")


def _com_vtbl_call(obj_ptr: ctypes.c_void_p, idx: int, restype, *arg_pairs):
    vtbl = ctypes.cast(
        ctypes.cast(obj_ptr, ctypes.POINTER(ctypes.c_void_p))[0],
        ctypes.POINTER(ctypes.c_void_p),
    )
    proto = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *[a[0] for a in arg_pairs])
    return proto(vtbl[idx])(obj_ptr, *[a[1] for a in arg_pairs])


def _con_endpoint_volumen(callback):
    ole32 = ctypes.OleDLL("ole32")
    try:
        ole32.CoInitializeEx(None, 2)
    except OSError:
        pass

    enum_ptr = ctypes.c_void_p()
    dev_ptr = ctypes.c_void_p()
    aev_ptr = ctypes.c_void_p()
    try:
        ole32.CoCreateInstance(
            ctypes.byref(_CLSID_MM_DEVICE_ENUMERATOR), None, 23,
            ctypes.byref(_IID_IMM_DEVICE_ENUMERATOR), ctypes.byref(enum_ptr),
        )
        _com_vtbl_call(
            enum_ptr, 4, ctypes.HRESULT,
            (wintypes.INT, 0), (wintypes.INT, 1),
            (ctypes.POINTER(ctypes.c_void_p), ctypes.byref(dev_ptr)),
        )
        _com_vtbl_call(
            dev_ptr, 3, ctypes.HRESULT,
            (ctypes.POINTER(_GUID), ctypes.byref(_IID_IAUDIO_ENDPOINT_VOLUME)),
            (wintypes.DWORD, 23), (ctypes.c_void_p, None),
            (ctypes.POINTER(ctypes.c_void_p), ctypes.byref(aev_ptr)),
        )
        return callback(aev_ptr)
    finally:
        for ptr in (aev_ptr, dev_ptr, enum_ptr):
            if ptr and ptr.value:
                try:
                    _com_vtbl_call(ptr, 2, wintypes.ULONG)
                except Exception:
                    pass


def obtener_volumen() -> tuple[int, bool]:
    def _leer(aev_ptr):
        lvl = ctypes.c_float()
        mute = wintypes.BOOL()
        _com_vtbl_call(aev_ptr, 9, ctypes.HRESULT, (ctypes.POINTER(ctypes.c_float), ctypes.byref(lvl)))
        _com_vtbl_call(aev_ptr, 15, ctypes.HRESULT, (ctypes.POINTER(wintypes.BOOL), ctypes.byref(mute)))
        return int(round(lvl.value * 100.0)), bool(mute.value)

    return _con_endpoint_volumen(_leer)


def fijar_volumen(porcentaje: int) -> int:
    nivel = max(0, min(100, int(porcentaje)))

    def _aplicar(aev_ptr):
        _com_vtbl_call(
            aev_ptr, 7, ctypes.HRESULT,
            (ctypes.c_float, nivel / 100.0), (ctypes.c_void_p, None),
        )
        if nivel > 0:
            _com_vtbl_call(aev_ptr, 14, ctypes.HRESULT, (wintypes.BOOL, 0), (ctypes.c_void_p, None))
        return nivel

    return _con_endpoint_volumen(_aplicar)


def cambiar_volumen(delta: int) -> int:
    actual, _ = obtener_volumen()
    return fijar_volumen(max(0, min(100, actual + delta)))


def silenciar_volumen(estado: bool) -> None:
    def _mute(aev_ptr):
        _com_vtbl_call(aev_ptr, 14, ctypes.HRESULT, (wintypes.BOOL, 1 if estado else 0), (ctypes.c_void_p, None))

    _con_endpoint_volumen(_mute)


def _resolver_lnk_lote(rutas_lnk: list[Path]) -> dict[str, str]:
    """Resuelve TargetPath de múltiples archivos .lnk en una sola llamada PowerShell."""
    if not rutas_lnk:
        return {}
    try:
        rutas_json = json.dumps([str(p) for p in rutas_lnk], ensure_ascii=False)
        script = (
            "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;"
            "$ErrorActionPreference='SilentlyContinue';"
            "$sh=New-Object -ComObject WScript.Shell;"
            f"$paths=ConvertFrom-Json @'\n{rutas_json}\n'@;"
            "$res=@{};"
            "foreach($p in $paths){"
            "$t=$sh.CreateShortcut($p).TargetPath;"
            "if($t){$res[$p]=$t}"
            "};"
            "$res | ConvertTo-Json -Compress"
        )
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=8, creationflags=CREATE_NO_WINDOW,
        )
        raw = (proc.stdout or "").strip()
        if proc.returncode == 0 and raw:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return parsed
    except Exception:
        pass
    return {}


def _leer_url_archivo(ruta: Path) -> str:
    try:
        for linea in ruta.read_text(encoding="utf-8", errors="ignore").splitlines():
            if linea.strip().upper().startswith("URL="):
                return linea.strip()[4:].strip()
    except OSError:
        pass
    return ""


def _es_nombre_ignorable(nombre: str) -> bool:
    n = normalizar(nombre)
    return not n or any(tok in n for tok in PALABRAS_IGNORAR_INDEX)


def _inferir_proceso(nombre_norm: str, comando: str) -> str:
    cmd_lower = comando.lower()
    if cmd_lower.endswith(".exe") and not cmd_lower.startswith("shell:"):
        return Path(comando).name
    if nombre_norm in PROCESOS_CONOCIDOS:
        return PROCESOS_CONOCIDOS[nombre_norm]
    for clave, proc in PROCESOS_CONOCIDOS.items():
        if clave in nombre_norm:
            return proc
    return ""


def _expandir_digitos_alias(alias: str) -> list[str]:
    """Genera variantes habladas (español e inglés) de dígitos en títulos indexados."""
    digitos_es = {
        "0": "cero", "1": "uno", "2": "dos", "3": "tres", "4": "cuatro",
        "5": "cinco", "6": "seis", "7": "siete", "8": "ocho", "9": "nueve",
    }
    digitos_mix = {**digitos_es, "4": "for"}
    tokens = alias.split()
    variantes: list[str] = []

    if any(t == "3k" for t in tokens):
        variantes.append(" ".join("tres mil" if t == "3k" else t for t in tokens))

    if any(t in digitos_es for t in tokens):
        v_es = " ".join(digitos_es.get(t, t) for t in tokens)
        v_mix = " ".join(digitos_mix.get(t, t) for t in tokens)
        for v in (v_es, v_mix):
            if v != alias and v not in variantes:
                variantes.append(v)
    return variantes


def _agregar_entrada(indice: list[dict], vistos: set[tuple[str, str]], nombre: str, comando: str,
                     proceso: str = "", tipo: str = "app", aliases: list[str] | None = None,
                     prioridad: int = 70):
    nombre_limpio = " ".join(nombre.split())
    norm = normalizar(nombre_limpio)
    if not norm or not comando:
        return
    if not proceso:
        proceso = _inferir_proceso(norm, comando)

    clave_dedup = (norm, comando.lower())
    if clave_dedup in vistos:
        return
    vistos.add(clave_dedup)

    lista_aliases: list[str] = []
    for base in [norm] + [normalizar(a) for a in (aliases or [])]:
        if not base:
            continue
        for cand in [base] + _expandir_digitos_alias(base):
            if cand and cand not in lista_aliases:
                lista_aliases.append(cand)

    indice.append({
        "nombre": nombre_limpio,
        "aliases": lista_aliases,
        "comando": comando,
        "proceso": proceso,
        "tipo": tipo,
        "prioridad": prioridad,
    })


def _recopilar_archivos_raiz(raices: list[tuple[Path, int, int]]) -> tuple[list[tuple[Path, str, int]], list[Path]]:
    """Recorre directorios seguros devolviendo entradas directas y .lnk pendientes de resolver."""
    pendientes_lnk: list[Path] = []
    entradas: list[tuple[Path, str, int]] = []

    for root, max_depth, prio in raices:
        try:
            if not root.exists():
                continue
        except OSError:
            continue

        root_parts = len(root.parts)
        try:
            for dirpath, dirnames, filenames in os.walk(root):
                depth = len(Path(dirpath).parts) - root_parts
                dirnames[:] = [
                    d for d in dirnames
                    if not d.startswith(".") and not _es_nombre_ignorable(d)
                ]
                if depth >= max_depth:
                    dirnames[:] = []

                for d in dirnames:
                    entradas.append((Path(dirpath) / d, "carpeta", prio))

                for fn in filenames:
                    p = Path(dirpath) / fn
                    ext = p.suffix.lower()
                    if ext == ".lnk":
                        if not _es_nombre_ignorable(p.stem):
                            pendientes_lnk.append(p)
                            entradas.append((p, "lnk", prio))
                    elif ext == ".url":
                        if not _es_nombre_ignorable(p.stem):
                            entradas.append((p, "url", prio))
                    elif ext == ".exe" and not _es_nombre_ignorable(p.stem):
                        entradas.append((p, "exe", prio))
        except OSError:
            continue
    return entradas, pendientes_lnk


def _obtener_start_apps() -> list[dict]:
    try:
        ps_cmd = "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json -Compress"
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=8, creationflags=CREATE_NO_WINDOW,
        )
        raw = (proc.stdout or "").strip()
        if proc.returncode == 0 and raw:
            data = json.loads(raw)
            return [data] if isinstance(data, dict) else (data if isinstance(data, list) else [])
    except Exception:
        pass
    return []


def _leer_app_paths_registro() -> list[tuple[str, str]]:
    resultados: list[tuple[str, str]] = []
    subruta = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.OpenKey(hive, subruta) as clave:
                idx = 0
                while True:
                    try:
                        sub = winreg.EnumKey(clave, idx)
                        idx += 1
                        with winreg.OpenKey(clave, sub) as subclave:
                            val, _ = winreg.QueryValueEx(subclave, None)
                            if val:
                                ruta = str(val).strip().strip('"')
                                resultados.append((Path(sub).stem, ruta))
                    except OSError:
                        break
        except OSError:
            continue
    return resultados


def construir_indice(entradas_manuales: list[dict]) -> list[dict]:
    """Construye el índice dinámico completo de apps, juegos y carpetas del PC."""
    indice: list[dict] = []
    vistos: set[tuple[str, str]] = set()

    for item in entradas_manuales:
        _agregar_entrada(
            indice, vistos,
            nombre=item["nombre"],
            comando=item["comando"],
            proceso=item.get("proceso", ""),
            tipo=item.get("tipo", "app"),
            aliases=item.get("aliases", []),
            prioridad=100,
        )

    userprofile = Path(os.environ.get("USERPROFILE", str(Path.home())))
    desktop = userprofile / "Desktop"
    appdata = Path(os.environ.get("APPDATA", ""))
    localappdata = Path(os.environ.get("LOCALAPPDATA", ""))

    carpetas_std = [
        ("Escritorio", desktop, ["desktop"]),
        ("Descargas", userprofile / "Downloads", ["downloads", "descarga"]),
        ("Documentos", userprofile / "Documents", ["documents"]),
        ("Imágenes", userprofile / "Pictures", ["imagenes", "galeria", "pictures"]),
        ("Música", userprofile / "Music", ["musica", "music"]),
        ("Videos", userprofile / "Videos", ["videos"]),
        ("Juegos", desktop / "Juegos", ["carpeta juegos", "games"]),
        ("Carpeta de usuario", userprofile, ["usuario", "perfil"]),
    ]
    for nombre, ruta, aliases in carpetas_std:
        try:
            if ruta.exists():
                _agregar_entrada(indice, vistos, nombre, str(ruta), "explorer.exe", "carpeta", aliases, 88)
        except OSError:
            pass

    if str(appdata):
        try:
            if appdata.exists():
                _agregar_entrada(
                    indice, vistos, "AppData", str(appdata), "explorer.exe", "carpeta",
                    ["appdata", "app data", "roaming", "a pepe data", "a pepe nata", "apdata", "ave vedada", "nave vedada"],
                    88,
                )
        except OSError:
            pass
    if str(localappdata):
        try:
            if localappdata.exists():
                _agregar_entrada(
                    indice, vistos, "AppData Local", str(localappdata), "explorer.exe", "carpeta",
                    ["appdata local", "local appdata", "a pepe data local"],
                    86,
                )
        except OSError:
            pass

    for letra in "abcdefghijklmnopqrstuvwxyz":
        raiz_disco = f"{letra.upper()}:\\"
        try:
            if os.path.exists(raiz_disco):
                aliases_disco = [f"disco {letra}", f"unidad {letra}"]
                for sp in LETRAS_DISCO_ES.get(letra, []):
                    aliases_disco.append(f"disco {sp}")
                    aliases_disco.append(f"unidad {sp}")
                _agregar_entrada(
                    indice, vistos, f"Disco {letra.upper()}", raiz_disco,
                    "explorer.exe", "carpeta", aliases_disco, 87,
                )
        except OSError:
            pass

    local_programs = localappdata / "Programs"
    appdata_sm = Path(os.environ.get("APPDATA", "")) / r"Microsoft\Windows\Start Menu\Programs"
    progdata_sm = Path(os.environ.get("ProgramData", r"C:\ProgramData")) / r"Microsoft\Windows\Start Menu\Programs"
    prog_files = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
    prog_files_x86 = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))

    raices = [
        (desktop / "Juegos", 2, 90),
        (desktop, 1, 80),
        (appdata_sm, 3, 72),
        (progdata_sm, 3, 72),
        (local_programs, 2, 65),
        (prog_files, 2, 60),
        (prog_files_x86, 2, 60),
    ]
    entradas_fs, pendientes_lnk = _recopilar_archivos_raiz(raices)
    lnk_targets = _resolver_lnk_lote(pendientes_lnk)

    for path, clase, prio in entradas_fs:
        if clase == "carpeta":
            if path.parent in (desktop, desktop / "Juegos"):
                _agregar_entrada(indice, vistos, path.name, str(path), "explorer.exe", "carpeta", None, prio)
        elif clase == "lnk":
            target = lnk_targets.get(str(path), "")
            proc = Path(target).name if target.lower().endswith(".exe") else ""
            _agregar_entrada(indice, vistos, path.stem, str(path), proc, "app", None, prio)
        elif clase == "url":
            url = _leer_url_archivo(path)
            if url and not url.lower().startswith(("http://", "https://")):
                _agregar_entrada(indice, vistos, path.stem, url, "", "app", None, prio)
        elif clase == "exe":
            _agregar_entrada(indice, vistos, path.stem, str(path), path.name, "app", None, prio)

    for app in _obtener_start_apps():
        nombre = str(app.get("Name") or "").strip()
        app_id = str(app.get("AppID") or "").strip()
        if not nombre or not app_id or _es_nombre_ignorable(nombre):
            continue
        if app_id.lower().startswith(("http://", "https://")):
            continue

        if app_id.lower().startswith("steam://"):
            comando = app_id
            proc = ""
        elif ":" in app_id and app_id.lower().endswith(".exe"):
            comando = app_id
            proc = Path(app_id).name
        else:
            comando = f"shell:AppsFolder\\{app_id}"
            proc = ""
        _agregar_entrada(indice, vistos, nombre, comando, proc, "app", None, 70)

    for nombre, ruta in _leer_app_paths_registro():
        if not _es_nombre_ignorable(nombre) and ruta:
            _agregar_entrada(indice, vistos, nombre, ruta, Path(ruta).name, "app", None, 62)

    return indice


def cargar_config():
    if not CONFIG_PATH.exists():
        raise FileNotFoundError(f"No se encontró {CONFIG_PATH}")

    with CONFIG_PATH.open("r", encoding="utf-8") as f:
        data = json.load(f)

    cooldown = float(data.get("cooldown_segundos", 3))
    nombre_asistente = normalizar(str(data.get("nombre_asistente", "jarvis")))
    alias_raw = data.get("alias_activacion", [])
    activaciones: list[str] = []
    for item in [nombre_asistente] + (alias_raw if isinstance(alias_raw, list) else [alias_raw]):
        act = normalizar(str(item))
        if act and act not in activaciones:
            activaciones.append(act)

    voz_respuesta = bool(data.get("voz_respuesta", True))
    sonido_confirmacion = bool(data.get("sonido_confirmacion", True))
    voz_neural_activa = bool(data.get("voz_neural_activa", True))
    voz_neural = str(data.get("voz_neural", "es-MX-JorgeNeural")).strip() or "es-MX-JorgeNeural"
    voz_neural_velocidad = str(data.get("voz_neural_velocidad", "+5%")).strip() or "+5%"
    contactos_raw = data.get("contactos_whatsapp", {})
    contactos_whatsapp = (
        {normalizar(str(k)): str(v).strip() for k, v in contactos_raw.items() if str(v).strip()}
        if isinstance(contactos_raw, dict) else {}
    )
    barra_default = {"whatsapp": [18, 0.432], "discord": [18, 0.464], "instagram": [18, 0.495]}
    barra_raw = data.get("barra_lateral_opera", {})
    barra_lateral_opera = dict(barra_default)
    if isinstance(barra_raw, dict):
        for k, coords in barra_raw.items():
            kn = _normalizar_plataforma(str(k))
            if isinstance(coords, (list, tuple)) and len(coords) == 2:
                try:
                    barra_lateral_opera[kn] = [float(coords[0]), float(coords[1])]
                except (TypeError, ValueError):
                    pass
    habilitar_saludos = bool(data.get("habilitar_saludos", False))
    confianza_activacion = float(data.get("confianza_activacion", 0.25))
    qwen_raw = data.get("ia_qwen", {})
    if not isinstance(qwen_raw, dict):
        qwen_raw = {}
    respaldos_raw = qwen_raw.get("modelos_respaldo", ["qwen/qwen3.6-27b", "qwen/qwen3-32b"])
    if not isinstance(respaldos_raw, list):
        respaldos_raw = ["qwen/qwen3.6-27b", "qwen/qwen3-32b"]
    ia_qwen = {
        "activa": bool(qwen_raw.get("activa", True)),
        "proveedor": str(qwen_raw.get("proveedor", "auto")).strip() or "auto",
        "base_url": str(qwen_raw.get("base_url", "https://api.groq.com/openai/v1/chat/completions")).strip()
        or "https://api.groq.com/openai/v1/chat/completions",
        "modelo": str(qwen_raw.get("modelo", "qwen/qwen3.8-27b")).strip() or "qwen/qwen3.8-27b",
        "modelos_respaldo": [str(m).strip() for m in respaldos_raw if str(m).strip()],
        "archivo_api_key": str(qwen_raw.get("archivo_api_key", "qwen_key.txt")).strip() or "qwen_key.txt",
        "timeout_segundos": min(4.5, max(0.5, float(qwen_raw.get("timeout_segundos", 4.5)))),
        "max_tokens": max(32, min(512, int(qwen_raw.get("max_tokens", 180)))),
    }

    entradas_manuales: list[dict] = []
    for fuente in (data.get("atajos", {}), data.get("apps", {})):
        if not isinstance(fuente, dict):
            continue
        for clave, valor in fuente.items():
            clave_norm = normalizar(str(clave))
            for prefijo in ("abre ", "ejecuta ", "inicia "):
                if clave_norm.startswith(prefijo):
                    clave_norm = clave_norm[len(prefijo):].strip()
                    break
            if not clave_norm:
                continue

            if isinstance(valor, dict):
                comando = str(valor.get("comando", "")).strip()
                proceso = str(valor.get("proceso", "")).strip()
                nombre_voz = str(valor.get("nombre_voz", "")).strip() or clave_norm.title()
                tipo = str(valor.get("tipo", "app")).strip() or "app"
                aliases = valor.get("aliases", [])
                if not isinstance(aliases, list):
                    aliases = []
            else:
                comando = str(valor).strip()
                proceso = ""
                nombre_voz = clave_norm.title()
                tipo = "carpeta" if comando.lower() == "explorer.exe" else "app"
                aliases = []

            if comando:
                entradas_manuales.append({
                    "nombre": nombre_voz,
                    "comando": comando,
                    "proceso": proceso,
                    "tipo": tipo,
                    "aliases": [clave_norm] + [str(a) for a in aliases],
                })

    indice = construir_indice(entradas_manuales)
    return {
        "cooldown": cooldown,
        "nombre_asistente": nombre_asistente,
        "activaciones": activaciones,
        "voz_respuesta": voz_respuesta,
        "sonido_confirmacion": sonido_confirmacion,
        "voz_neural_activa": voz_neural_activa,
        "voz_neural": voz_neural,
        "voz_neural_velocidad": voz_neural_velocidad,
        "contactos_whatsapp": contactos_whatsapp,
        "barra_lateral_opera": barra_lateral_opera,
        "ia_qwen": ia_qwen,
        "habilitar_saludos": habilitar_saludos,
        "confianza_activacion": confianza_activacion,
        "entradas_manuales": entradas_manuales,
        "indice": indice,
        "mtime": CONFIG_PATH.stat().st_mtime,
    }


def _obtener_proceso_de_pid(pid: int) -> str:
    kernel32 = ctypes.windll.kernel32
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(512)
        size = wintypes.DWORD(512)
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return Path(buf.value).name
    finally:
        kernel32.CloseHandle(handle)
    return ""


def listar_ventanas_visibles() -> list[dict]:
    """Devuelve lista de ventanas visibles con hwnd, pid, clase, proceso y título."""
    user32 = ctypes.windll.user32
    ventanas: list[dict] = []
    EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _callback(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        titulo_buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, titulo_buf, length + 1)
        titulo = titulo_buf.value.strip()
        if not titulo:
            return True

        clase_buf = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(hwnd, clase_buf, 128)
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        ventanas.append({
            "hwnd": hwnd,
            "pid": pid.value,
            "clase": clase_buf.value,
            "proceso": _obtener_proceso_de_pid(pid.value),
            "titulo": titulo,
        })
        return True

    user32.EnumWindows(EnumWindowsProc(_callback), 0)
    return ventanas


def enfocar_ventana(hwnd: int) -> bool:
    """Restaura si está minimizada y trae al frente la ventana indicada sin pulsar Alt."""
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    fg_hwnd = user32.GetForegroundWindow()
    minimizada = bool(user32.IsIconic(hwnd))
    if hwnd == fg_hwnd and not minimizada:
        return True

    if minimizada:
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    else:
        user32.ShowWindow(hwnd, 5)  # SW_SHOW

    fg_tid = user32.GetWindowThreadProcessId(fg_hwnd, None) if fg_hwnd else 0
    target_tid = user32.GetWindowThreadProcessId(hwnd, None)
    cur_tid = kernel32.GetCurrentThreadId()

    attached_fg = False
    attached_tgt = False
    try:
        if fg_tid and fg_tid != cur_tid:
            attached_fg = bool(user32.AttachThreadInput(cur_tid, fg_tid, True))
        if target_tid and target_tid != cur_tid and target_tid != fg_tid:
            attached_tgt = bool(user32.AttachThreadInput(cur_tid, target_tid, True))
        user32.BringWindowToTop(hwnd)
        ok = bool(user32.SetForegroundWindow(hwnd))
        if not ok:
            user32.keybd_event(0x10, 0, 0, 0)  # VK_SHIFT
            user32.keybd_event(0x10, 0, 2, 0)
            user32.BringWindowToTop(hwnd)
            ok = bool(user32.SetForegroundWindow(hwnd))
        return ok
    finally:
        if attached_tgt:
            user32.AttachThreadInput(cur_tid, target_tid, False)
        if attached_fg:
            user32.AttachThreadInput(cur_tid, fg_tid, False)


def buscar_ventana_abierta(entrada: dict | None, objetivo: str, excluir_navegadores: bool = False) -> dict | None:
    ventanas = listar_ventanas_visibles()
    proc_obj = (entrada.get("proceso", "") if entrada else "").lower()
    tipo = entrada.get("tipo", "app") if entrada else "app"
    aliases = entrada.get("aliases", []) if entrada else [normalizar(objetivo)]

    if tipo == "carpeta" or proc_obj == "explorer.exe":
        carpetas = [v for v in ventanas if v["clase"] == "CabinetWClass"]
        if not carpetas:
            return None
        for v in carpetas:
            tit_norm = normalizar(v["titulo"])
            if any(a == "explorador" or a in tit_norm for a in aliases):
                return v
        return carpetas[0] if "explorador" in aliases else None

    if proc_obj:
        for v in ventanas:
            if v["proceso"].lower() == proc_obj and v["clase"] not in ("Progman", "Shell_TrayWnd"):
                return v

    for v in ventanas:
        if v["clase"] in ("Progman", "Shell_TrayWnd"):
            continue
        if excluir_navegadores and v["proceso"].lower() in NAVEGADORES_VENTANA:
            continue
        tit_norm = normalizar(v["titulo"])
        if any(a in tit_norm for a in aliases if len(a) >= 3):
            return v
    return None


def esta_proceso_activo(nombre_proceso: str) -> bool:
    if not nombre_proceso:
        return False
    try:
        proc = subprocess.run(
            ["tasklist", "/FI", f"IMAGENAME eq {nombre_proceso}", "/FO", "CSV", "/NH"],
            capture_output=True, text=True, encoding="mbcs", errors="replace",
            timeout=5, creationflags=CREATE_NO_WINDOW,
        )
        objetivo = nombre_proceso.lower()
        for fila in csv.reader(io.StringIO(proc.stdout or "")):
            if fila and fila[0].strip().lower() == objetivo:
                return True
    except Exception:
        pass
    return False


def cerrar_ventanas_explorador(objetivo_carpeta: str = "") -> bool:
    """Cierra ventanas del Explorador vía Shell.Application sin tocar explorer.exe."""
    obj_norm = normalizar(objetivo_carpeta)
    filtro = ""
    if obj_norm and obj_norm not in ("explorador", "explorador de archivos", "archivos", "este equipo", "este dispositivo", "mi pc"):
        safe = obj_norm.replace("'", "''")
        filtro = (
            " | Where-Object { "
            "(($_.LocationName + ' ' + $_.LocationURL).Normalize('FormD') -replace '\\p{Mn}','') "
            f"-imatch '{safe}' }}"
        )
    script = (
        "$sh=New-Object -ComObject Shell.Application;"
        "$wins=@($sh.Windows() | Where-Object { $_.FullName -like '*explorer.exe' }"
        f"{filtro});"
        "foreach($w in $wins){ $w.Quit() };"
        "Write-Output $wins.Count"
    )
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;" + script],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=6, creationflags=CREATE_NO_WINDOW,
        )
        return int((proc.stdout or "0").strip() or "0") > 0
    except Exception:
        return False


def buscar_proceso_activo_por_objetivo(objetivo: str) -> str:
    """Busca un proceso .exe en ejecución cuyo nombre coincida con el objetivo."""
    obj_norm = normalizar(EQUIVALENCIAS_FONETICAS.get(normalizar(objetivo), objetivo))
    if not obj_norm or len(obj_norm) < 3:
        return ""
    try:
        proc = subprocess.run(
            ["tasklist", "/FO", "CSV", "/NH"],
            capture_output=True, text=True, encoding="mbcs", errors="replace",
            timeout=5, creationflags=CREATE_NO_WINDOW,
        )
        for fila in csv.reader(io.StringIO(proc.stdout or "")):
            if not fila:
                continue
            exe = fila[0].strip()
            stem_norm = normalizar(Path(exe).stem)
            if exe.lower() not in PROCESOS_PROTEGIDOS and stem_norm and (
                obj_norm == stem_norm or obj_norm in stem_norm or stem_norm in obj_norm
            ):
                return exe
    except Exception:
        pass
    return ""


def cerrar_proceso_detallado(nombre_proceso: str) -> str:
    """Intenta cerrar un proceso y distingue protegido, no_abierto, sin_permisos y cerrado."""
    proc_limpio = Path(nombre_proceso).name.strip()
    if not proc_limpio or proc_limpio.lower() in PROCESOS_PROTEGIDOS:
        return "protegido"
    if not esta_proceso_activo(proc_limpio):
        return "no_abierto"
    res = subprocess.run(
        ["taskkill", "/IM", proc_limpio, "/F"],
        capture_output=True, text=True, encoding="mbcs", errors="replace",
        timeout=6, creationflags=CREATE_NO_WINDOW,
    )
    if res.returncode == 0:
        return "cerrado"
    salida = ((res.stdout or "") + " " + (res.stderr or "")).lower()
    if "acceso denegado" in salida or "access is denied" in salida or esta_proceso_activo(proc_limpio):
        return "sin_permisos"
    return "no_abierto"


def _programar_tarea(retraso_seg: float, fn) -> None:
    timer = threading.Timer(retraso_seg, fn)
    timer.daemon = True
    timer.start()


def _apagar_monitor() -> None:
    ctypes.windll.user32.SendMessageW(0xFFFF, 0x0112, 0xF170, 2)


def _suspender_equipo() -> None:
    try:
        ok = bool(ctypes.windll.powrprof.SetSuspendState(0, 0, 0))
    except Exception:
        ok = False
    if not ok:
        subprocess.run(
            ["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"],
            capture_output=True, creationflags=CREATE_NO_WINDOW,
        )


def abrir_url_en_navegador(url: str, destino: str) -> None:
    """Abre una URL en el navegador solicitado o por defecto si no existe el binario."""
    rutas_nav = {
        "opera": [
            r"C:\Users\danie\AppData\Local\Programs\Opera GX\opera.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Programs\Opera\opera.exe"),
        ],
        "youtube": [
            r"C:\Users\danie\AppData\Local\Programs\Opera GX\opera.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Programs\Opera\opera.exe"),
        ],
        "chrome": [
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        ],
        "brave": [
            r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
            r"C:\Program Files (x86)\BraveSoftware\Brave-Browser\Application\brave.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\Application\brave.exe"),
        ],
        "edge": [
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        ],
    }
    candidatos = rutas_nav.get(destino, rutas_nav["opera"])
    exe = next((ruta for ruta in candidatos if ruta and os.path.exists(ruta)), "")
    if not exe:
        which_map = {"opera": "opera", "youtube": "opera", "chrome": "chrome", "brave": "brave", "edge": "msedge"}
        exe = shutil.which(which_map.get(destino, "opera")) or ""
    if exe:
        subprocess.Popen([exe, url], creationflags=CREATE_NO_WINDOW)
        return
    try:
        webbrowser.open(url)
    except Exception:
        abrir_objetivo(url)


def resolver_url_canal_youtube(nombre: str) -> str:
    """Resuelve la URL directa de un canal de YouTube mediante búsqueda local de canales."""
    nombre_limpio = " ".join(str(nombre).split()).strip()
    if not nombre_limpio:
        return "https://www.youtube.com"
    search_url = (
        "https://www.youtube.com/results?search_query="
        f"{urllib.parse.quote_plus(nombre_limpio)}&sp=EgIQAg%3D%3D"
    )
    try:
        req = urllib.request.Request(
            search_url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                "Accept-Language": "es-ES,es;q=0.9",
            },
        )
        with urllib.request.urlopen(req, timeout=4.0) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
        m = _RE_YT_CANAL_HTML.search(html)
        if m:
            return f"https://www.youtube.com{m.group(1).rstrip('.')}"
    except Exception:
        pass
    slug = _RE_NO_WORD.sub("", normalizar(nombre_limpio))
    if slug:
        return f"https://www.youtube.com/@{slug}"
    return search_url


class MotorVozNeural:
    """Síntesis de voz neural con edge-tts, caché MP3 local y reproducción MCI nativa."""

    def __init__(
        self,
        activa: bool = True,
        voz: str = "es-MX-JorgeNeural",
        velocidad: str = "+5%",
        cache_dir: Path = CACHE_VOZ_DIR,
        timeout_seg: float = 4.0,
    ):
        self.activa = activa
        self.voz = voz
        self.velocidad = velocidad
        self.cache_dir = Path(cache_dir)
        self.timeout_seg = timeout_seg
        self._lock = threading.Lock()
        self._cola: queue.Queue[Path | None] = queue.Queue()
        self._cancelar = threading.Event()
        self._detener = False
        self._hilo: threading.Thread | None = None

    def configurar(self, activa: bool, voz: str, velocidad: str) -> None:
        self.activa = bool(activa)
        self.voz = str(voz or "es-MX-JorgeNeural").strip()
        self.velocidad = str(velocidad or "+5%").strip()

    def ruta_cache(self, texto: str) -> Path:
        clave = f"{self.voz}|{self.velocidad}|{texto}".encode("utf-8")
        return self.cache_dir / f"{hashlib.sha1(clave).hexdigest()}.mp3"

    def _limpiar_cache_si_excede(self) -> None:
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            archivos = [p for p in self.cache_dir.glob("*.mp3") if p.is_file()]
            if len(archivos) <= CACHE_VOZ_MAX_ARCHIVOS:
                return
            archivos.sort(key=lambda p: p.stat().st_mtime)
            for viejo in archivos[: len(archivos) - CACHE_VOZ_MAX_ARCHIVOS]:
                try:
                    viejo.unlink(missing_ok=True)
                except OSError:
                    pass
        except OSError:
            pass

    def sintetizar_mp3(self, texto: str) -> Path | None:
        texto_limpio = " ".join(str(texto).split())
        if not self.activa or not texto_limpio:
            return None

        mp3_path = self.ruta_cache(texto_limpio)
        try:
            if mp3_path.exists() and mp3_path.stat().st_size > 0:
                return mp3_path
        except OSError:
            pass

        try:
            import edge_tts
        except Exception:
            return None

        tmp_path = mp3_path.with_suffix(".tmp")
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)

            async def _generar():
                comm = edge_tts.Communicate(texto_limpio, self.voz, rate=self.velocidad)
                await comm.save(str(tmp_path))

            asyncio.run(asyncio.wait_for(_generar(), timeout=self.timeout_seg))
            if tmp_path.exists() and tmp_path.stat().st_size > 0:
                tmp_path.replace(mp3_path)
                self._limpiar_cache_si_excede()
                return mp3_path
        except Exception:
            pass
        finally:
            try:
                if tmp_path.exists():
                    tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
        return None

    def _asegurar_hilo(self) -> None:
        with self._lock:
            if self._hilo is not None and self._hilo.is_alive():
                return
            self._detener = False
            self._hilo = threading.Thread(target=self._bucle_mci, daemon=True)
            self._hilo.start()

    @staticmethod
    def _mci(cmd: str) -> tuple[int, str]:
        buf = ctypes.create_unicode_buffer(128)
        rc = ctypes.windll.winmm.mciSendStringW(cmd, buf, 128, None)
        return int(rc), buf.value.strip().lower()

    def _bucle_mci(self) -> None:
        while not self._detener:
            try:
                item = self._cola.get(timeout=0.5)
            except queue.Empty:
                continue
            if item is None or self._detener:
                break

            while not self._cola.empty():
                try:
                    sig = self._cola.get_nowait()
                    if sig is None:
                        return
                    item = sig
                except queue.Empty:
                    break

            self._cancelar.clear()
            try:
                self._mci(f"close {MCI_ALIAS_VOZ}")
                rc_open, _ = self._mci(f'open "{item}" type mpegvideo alias {MCI_ALIAS_VOZ}')
                if rc_open != 0:
                    continue
                rc_play, _ = self._mci(f"play {MCI_ALIAS_VOZ}")
                if rc_play != 0:
                    self._mci(f"close {MCI_ALIAS_VOZ}")
                    continue
                while not self._detener and not self._cancelar.is_set():
                    rc_st, estado = self._mci(f"status {MCI_ALIAS_VOZ} mode")
                    if rc_st != 0 or estado in ("stopped", "not ready", ""):
                        break
                    time.sleep(0.05)
                self._mci(f"close {MCI_ALIAS_VOZ}")
            except Exception:
                pass

    def hablar(self, texto: str) -> bool:
        mp3 = self.sintetizar_mp3(texto)
        if mp3 is None:
            return False
        try:
            self._asegurar_hilo()
            self._cancelar.set()
            self._cola.put(mp3)
            return True
        except Exception:
            return False

    def detener(self) -> None:
        self._detener = True
        self._cancelar.set()
        try:
            self._cola.put(None)
        except Exception:
            pass


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t),
    ]


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t),
    ]


class _HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", _MOUSEINPUT), ("ki", _KEYBDINPUT), ("hi", _HARDWAREINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("union", _INPUT_UNION)]


VK_BACK = 0x08
VK_RETURN = 0x0D
VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12
VK_A = 0x41
VK_K = 0x4B
VK_T = 0x54
VK_V = 0x56
VK_W = 0x57
VK_DIVIDE = 0x6F


def copiar_al_portapapeles(texto: str) -> bool:
    """Copia texto Unicode (tildes y ñ) al portapapeles de Windows mediante CF_UNICODETEXT."""
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user32.SetClipboardData.restype = wintypes.HANDLE

    data = (str(texto) + "\0").encode("utf-16-le")
    for _ in range(3):
        if user32.OpenClipboard(None):
            break
        time.sleep(0.02)
    else:
        return False

    h_mem = None
    try:
        user32.EmptyClipboard()
        h_mem = kernel32.GlobalAlloc(0x0002, len(data))
        if not h_mem:
            return False
        ptr = kernel32.GlobalLock(h_mem)
        if not ptr:
            kernel32.GlobalFree(h_mem)
            return False
        ctypes.memmove(ptr, data, len(data))
        kernel32.GlobalUnlock(h_mem)
        if not user32.SetClipboardData(13, h_mem):
            kernel32.GlobalFree(h_mem)
            return False
        h_mem = None
        return True
    finally:
        user32.CloseClipboard()


def enviar_teclas(*teclas: int) -> None:
    """Envía pulsación combinada de teclas virtuales mediante SendInput."""
    if not teclas:
        return
    user32 = ctypes.windll.user32
    user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(_INPUT), ctypes.c_int]
    user32.SendInput.restype = wintypes.UINT

    eventos: list[_INPUT] = []
    for vk in teclas:
        eventos.append(_INPUT(type=1, union=_INPUT_UNION(ki=_KEYBDINPUT(wVk=vk, wScan=0, dwFlags=0, time=0, dwExtraInfo=0))))
    for vk in reversed(teclas):
        eventos.append(_INPUT(type=1, union=_INPUT_UNION(ki=_KEYBDINPUT(wVk=vk, wScan=0, dwFlags=0x0002, time=0, dwExtraInfo=0))))

    arr = (_INPUT * len(eventos))(*eventos)
    user32.SendInput(len(eventos), arr, ctypes.sizeof(_INPUT))


def enviar_pegar() -> None:
    enviar_teclas(VK_CONTROL, VK_V)


def enviar_enter() -> None:
    enviar_teclas(VK_RETURN)


def enviar_seleccionar_y_borrar() -> None:
    enviar_teclas(VK_CONTROL, VK_A)
    time.sleep(0.05)
    enviar_teclas(VK_BACK)


def enviar_busqueda_discord() -> None:
    enviar_teclas(VK_CONTROL, VK_K)


def enviar_busqueda_whatsapp() -> None:
    enviar_teclas(VK_CONTROL, VK_MENU, VK_DIVIDE)


def enviar_cerrar_pestana() -> None:
    enviar_teclas(VK_CONTROL, VK_W)


def enviar_nueva_pestana() -> None:
    enviar_teclas(VK_CONTROL, VK_T)


def enviar_reabrir_pestana() -> None:
    enviar_teclas(VK_CONTROL, VK_SHIFT, VK_T)


def hacer_clic_izquierdo(x: int, y: int) -> None:
    """Mueve el cursor a (x, y) y simula clic izquierdo mediante SendInput."""
    user32 = ctypes.windll.user32
    user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(_INPUT), ctypes.c_int]
    user32.SendInput.restype = wintypes.UINT
    user32.SetCursorPos(int(x), int(y))
    time.sleep(0.03)
    eventos = (
        _INPUT(type=0, union=_INPUT_UNION(mi=_MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=0x0002, time=0, dwExtraInfo=0))),
        _INPUT(type=0, union=_INPUT_UNION(mi=_MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=0x0004, time=0, dwExtraInfo=0))),
    )
    arr = (_INPUT * 2)(*eventos)
    user32.SendInput(2, arr, ctypes.sizeof(_INPUT))


def abrir_objetivo(comando: str):
    if comando.lower().startswith("explorer.exe "):
        arg = comando[13:].strip().strip('"')
        subprocess.Popen(["explorer.exe", arg], creationflags=CREATE_NO_WINDOW)
        return
    if comando.lower().startswith("shell:"):
        subprocess.Popen(["explorer.exe", comando], creationflags=CREATE_NO_WINDOW)
        return
    try:
        os.startfile(comando)
    except OSError:
        subprocess.Popen(
            comando, shell=True,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW,
        )


def _enfocar_pestana_navegador_uia(objetivo_norm: str, navegador: str | None = None) -> bool:
    """Intenta seleccionar una pestaña abierta en navegadores vía UI Automation (timeout corto)."""
    safe = objetivo_norm.replace("'", "''")
    nav_proc_map = {"opera": "opera", "chrome": "chrome", "brave": "brave", "edge": "msedge", "firefox": "firefox"}
    proc_regex = f"^{nav_proc_map[navegador]}$" if navegador in nav_proc_map else "^(opera|chrome|msedge|brave|firefox)$"
    script = (
        "Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes;"
        "$root=[System.Windows.Automation.AutomationElement]::RootElement;"
        "$condWin=New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::Window);"
        "$condTab=New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::TabItem);"
        "$wins=$root.FindAll([System.Windows.Automation.TreeScope]::Children,$condWin);"
        "foreach($w in $wins){"
        "$pName=(Get-Process -Id $w.Current.ProcessId -ErrorAction SilentlyContinue).ProcessName;"
        f"if($pName -notmatch '{proc_regex}'){{continue}};"
        "$tabs=$w.FindAll([System.Windows.Automation.TreeScope]::Descendants,$condTab);"
        "foreach($t in $tabs){"
        "$n=($t.Current.Name.Normalize('FormD') -replace '\\p{Mn}','');"
        f"if($n.IndexOf('{safe}',[System.StringComparison]::OrdinalIgnoreCase) -ge 0){{"
        "try{$t.GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern).Select()}catch{"
        "try{$t.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()}catch{}"
        "};"
        "Write-Output ([int64]$w.Current.NativeWindowHandle); exit 0"
        "}}}"
    )
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=2.5, creationflags=CREATE_NO_WINDOW,
        )
        out = (proc.stdout or "").strip()
        if proc.returncode == 0 and out.lstrip("-").isdigit():
            enfocar_ventana(int(out))
            return True
    except Exception:
        pass
    return False


def cerrar_pestana_por_nombre(objetivo: str, navegador: str | None = None) -> str:
    """Busca una pestaña abierta por título, la enfoca, espera 0.15s y envía Ctrl+W."""
    obj_norm = normalizar(objetivo)
    obj_busqueda = EQUIVALENCIAS_FONETICAS.get(obj_norm, obj_norm)
    if not obj_busqueda:
        return f"Lo siento, no puedo cerrar {objetivo} porque no está abierto"

    if navegador is None:
        encontrado = _enfocar_pestana_navegador_uia(obj_busqueda)
    else:
        try:
            encontrado = _enfocar_pestana_navegador_uia(obj_busqueda, navegador=navegador)
        except TypeError:
            encontrado = _enfocar_pestana_navegador_uia(obj_busqueda)

    if encontrado:
        time.sleep(0.15)
        enviar_cerrar_pestana()
        return f"Cerrando la pestaña de {objetivo}"
    return f"Lo siento, no puedo cerrar {objetivo} porque no está abierto"


def buscar_y_enfocar_ventana_o_pestana(objetivo: str) -> tuple[bool, str]:
    """Busca ventanas visibles o pestañas de navegador cuyo título coincida con el objetivo."""
    obj_norm = normalizar(EQUIVALENCIAS_FONETICAS.get(normalizar(objetivo), objetivo))
    if not obj_norm:
        return False, ""
    obj_fon = normalizar_fonetica(obj_norm)
    ventanas = listar_ventanas_visibles()

    mejor_hwnd = None
    mejor_score = 0.0
    tiene_navegador = False

    for v in ventanas:
        if v["clase"] in ("Progman", "Shell_TrayWnd"):
            continue
        proc_lower = v["proceso"].lower()
        if proc_lower in NAVEGADORES_VENTANA:
            tiene_navegador = True

        tit_norm = normalizar(v["titulo"])
        stem_norm = normalizar(Path(v["proceso"]).stem) if v["proceso"] else ""
        segmentos = [normalizar(s) for s in _RE_SEP_TITULO.split(v["titulo"]) if s.strip()]

        score = 0.0
        if obj_norm == tit_norm or obj_norm == stem_norm or obj_norm in segmentos:
            score = 1.0
        elif len(obj_norm) >= 3 and (obj_norm in tit_norm or (stem_norm and obj_norm in stem_norm)):
            score = 0.92
        else:
            for cand in [tit_norm, stem_norm] + segmentos:
                if not cand:
                    continue
                r = max(
                    difflib.SequenceMatcher(None, obj_norm, cand).ratio(),
                    difflib.SequenceMatcher(None, obj_fon, normalizar_fonetica(cand)).ratio() * 0.97,
                )
                if r > score:
                    score = r

        if score >= 0.78 and score > mejor_score:
            mejor_score = score
            mejor_hwnd = v["hwnd"]

    if mejor_hwnd is not None:
        enfocar_ventana(mejor_hwnd)
        return True, f"Mostrando la ventana de {objetivo}"

    if tiene_navegador and len(obj_norm) >= 3 and _enfocar_pestana_navegador_uia(obj_norm):
        return True, f"Mostrando la pestaña de {objetivo}"

    return False, ""


def _normalizar_segmento_ruta(seg: str) -> str:
    s = normalizar(seg)
    s = EQUIVALENCIAS_FONETICAS.get(s, s)
    if s in ("minecraft launcher", "main crack", "main kraft", "maicra", "maincraft", "maincraf"):
        return "minecraft"
    return s


def resolver_ruta_hablada(objetivo: str) -> dict | None:
    """Resuelve rutas habladas con 'punto ...' (p. ej. 'a pepe data punto main crack')."""
    obj_norm = normalizar(objetivo)
    if not obj_norm or (" punto " not in obj_norm and not obj_norm.startswith("punto ")):
        return None

    userprofile = Path(os.environ.get("USERPROFILE", str(Path.home())))
    appdata = Path(os.environ.get("APPDATA", ""))
    localappdata = Path(os.environ.get("LOCALAPPDATA", ""))
    raices_map = {
        "appdata": appdata,
        "appdata local": localappdata,
        "escritorio": userprofile / "Desktop",
        "documentos": userprofile / "Documents",
        "descargas": userprofile / "Downloads",
        "usuario": userprofile,
        "carpeta de usuario": userprofile,
    }

    partes_raw = [p.strip() for p in obj_norm.split("punto") if p.strip()]
    if not partes_raw:
        return None

    if obj_norm.startswith("punto "):
        bases = [p for p in (appdata, Path(r"J:\launchers"), localappdata, userprofile) if str(p)]
        sub_partes = partes_raw
    else:
        raiz_clave = _normalizar_segmento_ruta(partes_raw[0])
        base_primaria = raices_map.get(raiz_clave)
        if base_primaria is None or not str(base_primaria):
            return None
        bases = [base_primaria]
        if raiz_clave == "appdata" and any(_normalizar_segmento_ruta(p) == "minecraft" for p in partes_raw[1:]):
            bases.append(Path(r"J:\launchers"))
        sub_partes = partes_raw[1:]

    if not sub_partes:
        return None

    for base in bases:
        cur = base
        valido = True
        for seg in sub_partes:
            seg_norm = _normalizar_segmento_ruta(seg)
            seg_compact = seg_norm.replace(" ", "")
            candidatos = [
                cur / f".{seg_compact}",
                cur / f".{seg_norm}",
                cur / seg_norm,
                cur / seg_compact,
            ]
            encontrado = None
            for cand in candidatos:
                try:
                    if cand.exists():
                        encontrado = cand
                        break
                except OSError:
                    continue
            if encontrado is None:
                valido = False
                break
            cur = encontrado
        if valido:
            return {
                "nombre": cur.name,
                "aliases": [obj_norm, cur.name.lower()],
                "comando": str(cur),
                "proceso": "explorer.exe" if cur.is_dir() else (cur.name if cur.suffix.lower() == ".exe" else ""),
                "tipo": "carpeta" if cur.is_dir() else "app",
                "prioridad": 85,
            }
    return None


def buscar_en_disco_dinamico(
    objetivo: str,
    preferir_carpeta: bool = False,
    raices_extra: list[tuple[Path, int]] | None = None,
) -> dict | None:
    """Búsqueda BFS acotada en tiempo real (<= 1.5s, <= 4000 entradas) en disco."""
    obj_norm = normalizar(EQUIVALENCIAS_FONETICAS.get(normalizar(objetivo), objetivo))
    if not obj_norm or len(obj_norm) < 3:
        return None
    obj_fon = normalizar_fonetica(obj_norm)
    obj_tokens = set(obj_norm.split())

    userprofile = Path(os.environ.get("USERPROFILE", str(Path.home())))
    appdata = Path(os.environ.get("APPDATA", ""))
    localappdata = Path(os.environ.get("LOCALAPPDATA", ""))

    raices: list[tuple[Path, int]] = []
    if raices_extra:
        raices.extend(raices_extra)
    raices.append((userprofile, 2))
    if str(appdata):
        raices.append((appdata, 2))
    if str(localappdata):
        raices.append((localappdata, 2))
    for letra in "abcdefghijklmnopqrstuvwxyz":
        d = Path(f"{letra.upper()}:\\")
        try:
            if d.exists():
                raices.append((d, 2))
        except OSError:
            pass

    t_inicio = time.monotonic()
    revisados = 0
    mejor_score = 0.0
    mejor_item: tuple[Path, bool] | None = None

    cola: deque[tuple[Path, int, int]] = deque()
    vistos_dirs: set[str] = set()
    for root, max_d in raices:
        cola.append((root, 0, max_d))

    while cola and revisados < 4000 and (time.monotonic() - t_inicio) < 1.5:
        ruta_dir, depth, max_d = cola.popleft()
        clave_dir = str(ruta_dir).lower()
        if clave_dir in vistos_dirs:
            continue
        vistos_dirs.add(clave_dir)

        try:
            with os.scandir(ruta_dir) as it:
                for entry in it:
                    revisados += 1
                    if revisados >= 4000 or (time.monotonic() - t_inicio) >= 1.5:
                        break
                    nombre = entry.name
                    nombre_lower = nombre.lower()
                    try:
                        es_dir = entry.is_dir(follow_symlinks=False)
                    except OSError:
                        continue

                    if es_dir:
                        if nombre_lower in CARPETAS_IGNORAR_DISCO:
                            continue
                        if depth + 1 <= max_d and not (nombre.startswith(".") and depth >= max_d):
                            cola.append((Path(entry.path), depth + 1, max_d))
                        cand_str = normalizar(nombre.lstrip("."))
                    else:
                        ext = Path(nombre).suffix.lower()
                        if ext not in (".exe", ".lnk", ".url") or _es_nombre_ignorable(Path(nombre).stem):
                            continue
                        cand_str = normalizar(Path(nombre).stem)

                    if not cand_str:
                        continue
                    cand_fon = normalizar_fonetica(cand_str)
                    cand_tokens = set(cand_str.split())
                    if obj_norm == cand_str or obj_fon == cand_fon:
                        score = 1.0
                    elif obj_tokens and obj_tokens.issubset(cand_tokens) and len(obj_norm) >= 4:
                        score = 0.92
                    else:
                        score = max(
                            difflib.SequenceMatcher(None, obj_norm, cand_str).ratio(),
                            difflib.SequenceMatcher(None, obj_fon, cand_fon).ratio() * 0.98,
                        )
                    if preferir_carpeta and es_dir:
                        score += 0.04
                    if score >= 0.80 and score > mejor_score:
                        mejor_score = score
                        mejor_item = (Path(entry.path), es_dir)
        except OSError:
            continue

    if not mejor_item:
        return None

    path_res, es_dir = mejor_item
    if es_dir:
        return {
            "nombre": path_res.name,
            "aliases": [obj_norm, normalizar(path_res.name)],
            "comando": str(path_res),
            "proceso": "explorer.exe",
            "tipo": "carpeta",
            "prioridad": 80,
        }

    ext = path_res.suffix.lower()
    comando = str(path_res)
    proc = path_res.name if ext == ".exe" else ""
    if ext == ".lnk":
        target = _resolver_lnk_lote([path_res]).get(str(path_res), "")
        if target.lower().endswith(".exe"):
            proc = Path(target).name
    elif ext == ".url":
        url = _leer_url_archivo(path_res)
        if url:
            comando = url

    return {
        "nombre": path_res.stem,
        "aliases": [obj_norm, normalizar(path_res.stem)],
        "comando": comando,
        "proceso": proc,
        "tipo": "app",
        "prioridad": 75,
    }


def buscar_en_indice(objetivo: str, indice: list[dict], preferir_carpeta: bool = False) -> dict | None:
    """Busca la mejor coincidencia en el índice mediante equivalencias, tokens y difflib."""
    obj_norm = normalizar(objetivo)
    if not obj_norm:
        return None
    obj_norm = EQUIVALENCIAS_FONETICAS.get(obj_norm, obj_norm)
    obj_fon = normalizar_fonetica(obj_norm)
    obj_tokens = set(obj_norm.split())

    mejor_entrada = None
    mejor_puntaje = 0.0

    for entrada in indice:
        tipo_bonus = 0.08 if (preferir_carpeta and entrada["tipo"] == "carpeta") else 0.0
        prio_bonus = entrada.get("prioridad", 60) * 0.0005
        mejor_alias = 0.0

        for alias in entrada["aliases"]:
            alias_fon = normalizar_fonetica(alias)
            alias_tokens = set(alias.split())

            if obj_norm == alias:
                puntaje = 1.0
            elif obj_fon and obj_fon == alias_fon:
                puntaje = 0.97
            elif obj_tokens and len(obj_norm) >= 4 and obj_tokens.issubset(alias_tokens):
                puntaje = 0.90 + 0.06 * (len(obj_tokens) / max(1, len(alias_tokens)))
            elif len(obj_norm) <= 3 or len(alias) <= 3:
                puntaje = 0.0
            else:
                r_texto = difflib.SequenceMatcher(None, obj_norm, alias).ratio()
                r_fon = difflib.SequenceMatcher(None, obj_fon, alias_fon).ratio()
                overlap = (len(obj_tokens & alias_tokens) / max(len(obj_tokens), len(alias_tokens))) if alias_tokens else 0.0
                substr = 0.88 if (len(obj_norm) >= 4 and obj_norm in alias) else 0.0
                puntaje = max(r_texto, r_fon * 0.98, overlap * 0.92, substr)

            if puntaje > mejor_alias:
                mejor_alias = puntaje

        total = mejor_alias + tipo_bonus + prio_bonus
        if mejor_alias >= 0.72 and total > mejor_puntaje:
            mejor_puntaje = total
            mejor_entrada = entrada

    return mejor_entrada


def _es_variante_activacion(tok: str, exact_set: set[str]) -> tuple[bool, bool]:
    if tok in exact_set:
        return True, True
    if tok in VARIANTES_ACTIVACION:
        return True, False
    if len(tok) >= 4:
        fon_tok = normalizar_fonetica(tok)
        if difflib.SequenceMatcher(None, fon_tok, "jarbis").ratio() >= 0.72:
            return True, False
        if difflib.SequenceMatcher(None, tok, "jarvis").ratio() >= 0.72:
            return True, False
    return False, False


def extraer_desde_activacion(resultado: dict, activaciones: list[str], min_conf_act: float = 0.25) -> tuple[str | None, int]:
    """Detecta la última aparición válida de 'jarvis' o variantes seguida de un verbo de comando."""
    texto = normalizar(resultado.get("text", ""))
    if not texto or not activaciones:
        return None, 0

    palabras_texto = texto.split()
    act_set = set(activaciones)
    palabras_res = resultado.get("result")

    def _conf_en(pos: int) -> float | None:
        if isinstance(palabras_res, list) and 0 <= pos < len(palabras_res):
            w = palabras_res[pos]
            if isinstance(w, dict) and "conf" in w:
                return float(w.get("conf", 0.0))
        return None

    mejor_con_verbo = None
    mejor_exacto = None

    i = 0
    while i < len(palabras_texto):
        consumidos = 0
        es_exacto = False

        if i + 1 < len(palabras_texto) and (palabras_texto[i], palabras_texto[i + 1]) in VARIANTES_ACTIVACION_DOBLES:
            consumidos = 2
        else:
            coincide, es_exacto = _es_variante_activacion(palabras_texto[i], act_set)
            if coincide:
                consumidos = 1

        if consumidos > 0:
            siguiente_idx = i + consumidos
            if siguiente_idx < len(palabras_texto):
                siguiente_tok = palabras_texto[siguiente_idx]
                idx_cmd = siguiente_idx
                if siguiente_tok not in VERBOS_COMANDO:
                    for offset in (1, 2):
                        cand_idx = siguiente_idx + offset
                        if cand_idx < len(palabras_texto) and all(
                            palabras_texto[k] in RELLENO_PRE_VERBO for k in range(siguiente_idx, cand_idx)
                        ):
                            tok_cand = palabras_texto[cand_idx]
                            if tok_cand in VERBOS_COMANDO or (
                                cand_idx + 1 < len(palabras_texto)
                                and tok_cand in ("abre", "cierra")
                                and palabras_texto[cand_idx + 1] == "me"
                            ):
                                idx_cmd = cand_idx
                                break

                tok_cmd = palabras_texto[idx_cmd]
                resto = " ".join(palabras_texto[idx_cmd:]).strip()
                es_con_vol = (
                    tok_cmd == "con"
                    and idx_cmd + 1 < len(palabras_texto)
                    and (
                        palabras_texto[idx_cmd + 1] in ("volumen", "sonido", "audio")
                        or (
                            palabras_texto[idx_cmd + 1] == "el"
                            and idx_cmd + 2 < len(palabras_texto)
                            and palabras_texto[idx_cmd + 2] in ("volumen", "sonido", "audio")
                        )
                    )
                )
                if tok_cmd in VERBOS_COMANDO or es_con_vol or (
                    idx_cmd + 1 < len(palabras_texto)
                    and tok_cmd in ("abre", "cierra")
                    and palabras_texto[idx_cmd + 1] == "me"
                ):
                    mejor_con_verbo = (resto, idx_cmd)
                elif es_exacto:
                    resto_exacto = " ".join(palabras_texto[siguiente_idx:]).strip()
                    conf = _conf_en(i)
                    if resto_exacto and (conf is None or conf >= min_conf_act):
                        mejor_exacto = (resto_exacto, siguiente_idx)
            i += consumidos
        else:
            i += 1

    if mejor_con_verbo is not None:
        return mejor_con_verbo
    if mejor_exacto is not None:
        return mejor_exacto
    return None, 0


_RE_ULTIMO_YT = re.compile(r"^(?:(?:el|lo)\s+)?ultimo(?:\s+(?:episodio|video|capitulo))?\s+de\s+(.+)$")
_RE_CANAL_YT_BUSCAR = re.compile(
    r"^(?:(?:(?:en|por)\s+)?you\s*tube|opera(?:\s+(?:gx|equis|x|ellis))?)\s+y\s+(?:entra|entrar|anda|andate|ve|vete|abre|abreme)\s+(?:(?:al|a\s+el|en\s+el|el)\s+)?canal\s+(?:de\s+)?(.+)$"
    r"|^(?:(?:en|por)\s+you\s*tube\s+)?(?:(?:al|a\s+el|en\s+el|el)\s+)?canal\s+(?:de\s+)?(.+)$"
)
_RE_CANAL_YT_ABRIR = re.compile(r"^(?:(?:al|a\s+el|en\s+el|el|a|en)\s+)?canal\s+(?:de\s+)?(.+)$")


def _limpiar_sufijo_canal_yt(nombre: str) -> str:
    limpio = " ".join(nombre.split()).strip()
    changed = True
    while changed and limpio:
        changed = False
        for suf in (" por favor", " en youtube", " en you tube", " por youtube", " por you tube"):
            if limpio.endswith(suf):
                limpio = limpio[:-len(suf)].strip()
                changed = True
    return limpio


def _parsear_canal_youtube(verbo: str, resto: str) -> dict | None:
    r = " ".join(normalizar(resto).split())
    if not r:
        return None
    if verbo in VERBOS_BUSCAR:
        m = _RE_CANAL_YT_BUSCAR.match(r)
        if m:
            canal = _limpiar_sufijo_canal_yt(m.group(1) or m.group(2) or "")
            if canal:
                return {"accion": "youtube_canal", "canal": canal}
    elif verbo in VERBOS_ABRIR:
        m = _RE_CANAL_YT_ABRIR.match(r)
        if m:
            canal = _limpiar_sufijo_canal_yt(m.group(1))
            if canal:
                return {"accion": "youtube_canal", "canal": canal}
    return None


def _parsear_busqueda_web(resto: str) -> dict | None:
    t = normalizar(resto)
    t = " ".join(t.replace("por favor", " ").split())
    for relleno in ("en el navegador de ", "en el navegador ", "en navegador "):
        t = t.replace(relleno, "en ")
    t = " ".join(t.split())
    if not t:
        return None

    patrones_destino = [
        ("youtube", "YouTube", (
            "en el youtube", "en el you tube", "por el youtube", "por el you tube",
            "en youtube", "en you tube", "por youtube", "por you tube",
        )),
        ("brave", "Brave", ("en navegador brave", "en brave", "en breiv")),
        ("edge", "Microsoft Edge", ("en microsoft edge", "en edge")),
        ("chrome", "Google Chrome", (
            "en google chrome", "en gold crown", "en gol crown", "en gogle crome",
            "en gugel crom", "en chrome", "en crome", "en cromo",
            "en google", "en crown", "en gould", "en would", "en gula",
            "en crom", "en croma",
        )),
        ("opera", "Opera GX", (
            "en opera gx", "en operas equis", "en opera equis",
            "en operas ellis", "en opera ellis", "en opera x", "en opera",
        )),
    ]

    destino = "opera"
    nombre_destino = "Opera GX"
    consulta = t

    for dest_id, dest_nom, marcadores in patrones_destino:
        encontrado = False
        for m in marcadores:
            if consulta.endswith(" " + m):
                consulta = consulta[:-(len(m) + 1)].strip()
                destino, nombre_destino, encontrado = dest_id, dest_nom, True
                break
            if consulta.startswith(m + " "):
                consulta = consulta[len(m) + 1:].strip()
                destino, nombre_destino, encontrado = dest_id, dest_nom, True
                break
        if encontrado:
            break

    if not consulta:
        return None

    if destino in ("opera", "youtube"):
        m_ult = _RE_ULTIMO_YT.match(consulta)
        if m_ult:
            tema = m_ult.group(1).strip()
            if tema:
                return {"accion": "youtube_ultimo", "tema": tema}

    return {
        "accion": "buscar_web",
        "consulta": consulta,
        "destino": destino,
        "nombre_destino": nombre_destino,
    }


_PLAT_PATRON = r"(?:whatsapp|wsp|wasap|guasap|whats\s+app|whats|guasa|wasa|discord|dc|discor|de\s+ce|instagram|ig|insta|i\s+ge)"
_RE_PLAT_EN_OPERA = re.compile(
    rf"^({_PLAT_PATRON})\s+(?:(?:dentro\s+de|en)\s+(?:(?:el|la)\s+)?(?:navegador\s+)?|(?:de|en)\s+(?:la\s+)?)?(?:barra\s+lateral(?:\s+de\s+opera(?:\s+(?:gx|equis|x))?)?|opera(?:\s+(?:gx|equis|x))?)$"
)
_RE_CHAT_ABRIR = re.compile(r"^(?:el\s+)?chat\s+(?:de|con)\s+(.+)$")
_RE_EN_PLAT_FINAL = re.compile(rf"^(.+?)\s+(?:en|por)\s+({_PLAT_PATRON})(?:\s+(?:dentro\s+de|en|de)\s+opera(?:\s+(?:gx|equis|x))?)?$")
_RE_SUFIJO_ENVIAR = re.compile(r"\s+y\s+(?:mandalo|envialo|mandar|enviar)$")
_RE_EN_EL_CHAT = re.compile(r"^(.+?)\s+en\s+(?:el\s+)?chat\s+(?:de|con)\s+(.+)$")
_RE_MSG_A_INICIO = re.compile(r"^(?:(?:un|el)\s+mensaje\s+)?a\s+(.+)$")
_RE_QUE_DIGA = re.compile(r"^(.+?)\s+(?:que\s+diga|diciendo|que\s+dice)\s+(.+)$")
_RE_PLAT_EN_MEDIO = re.compile(rf"^(.+?)\s+(?:en|por)\s+({_PLAT_PATRON})\s+(.+)$")

_NAV_PATRONES = (
    ("opera", re.compile(r"\b(?:opera|operas)\b")),
    ("brave", re.compile(r"\b(?:brave|breiv)\b")),
    ("edge", re.compile(r"\bedge\b")),
    ("chrome", re.compile(r"\b(?:google\s+chrome|chrome|crome|crom|cromo|google|gogle|gugle|gugel|gugol|gold\s+crown|gol\s+crown|crown|gould|would|gula)\b")),
)
_RE_SOLO_NAV = re.compile(
    r"^(?:(?:el|la)\s+)?(?:navegador\s+)?(?:opera(?:\s+(?:gx|equis|x|ellis))?|operas(?:\s+(?:gx|equis|x|ellis))?"
    r"|google\s+chrome|chrome|crome|crom|cromo|google|gogle|gugle|gugel|gugol|gold\s+crown|gol\s+crown|crown|gould|would|gula"
    r"|brave|breiv|microsoft\s+edge|edge)$"
)
_RE_CERRAR_EN_NAV = re.compile(r"^(.+?)\s+(?:dentro\s+de|en)\s+(.+)$")
_RE_CERRAR_OBJ_NAV = re.compile(r"^(.+?)\s+(?:dentro\s+de|en|de)\s+(.+)$")
_RE_PREP_NAV_SOLO = re.compile(r"^(?:dentro\s+de|en)\s+(.+)$")
_RE_PESTANA_OBJ = re.compile(r"\bpestanas?(?:\s+de)?\s+(.+)$")
_RE_PESTANA_DE_SITIO = re.compile(
    r"\bpestanas?\s+de\s+(?!opera|chrome|crome|cromo|google|gould|would|gula|gold|gol|crown|brave|breiv|edge)\w+"
)
_PALABRAS_PESTANA_GENERICA = {
    "esta", "este", "esa", "ese", "actual", "ultima", "ultimas", "ultimo", "ultimos",
    "que", "abriste", "abierta", "abiertas", "anterior", "siguiente", "reciente", "numero",
    "el", "la", "los", "las", "de", "del", "en", "a", "por", "favor", "y", "cien", "ciento",
}

_VERBOS_MENSAJERIA_ENVIO = {
    "escribe", "escribir", "escribeme", "escribele",
    "dicta", "dictar", "manda", "mandar", "mandale",
    "envia", "enviar", "enviale", "dile", "di",
}
_NO_CONTACTOS_A = {
    "comer", "dormir", "salir", "ver", "hacer", "jugar", "trabajar",
    "estudiar", "comprar", "casa", "tiempo", "llegar", "volver",
    "ir", "estar", "ser", "tener",
}


def _limpiar_objetivo(frase: str, permitir_prep_a: bool = False) -> tuple[str, bool, bool, bool]:
    texto = normalizar(frase)
    es_solo_ventana = any(
        m in texto for m in ("ventana de ", "la ventana ", "pestana de ", "la pestana ")
    )
    forzar_nueva = False
    for marcador in FRASES_NUEVA_VENTANA:
        if marcador in texto:
            forzar_nueva = True
            texto = " ".join(texto.replace(marcador, " ").split())

    texto = " ".join(texto.replace("por favor", " ").split())
    tokens = texto.split()
    preferir_carpeta = any(t in ("carpeta", "directorio", "folder") for t in tokens)

    reemplazos_tok = {"lancher": "launcher", "louncher": "launcher", "lanzador": "launcher"}
    tokens = [reemplazos_tok.get(t, t) for t in tokens]

    if permitir_prep_a and tokens and tokens[0] == "a":
        tokens.pop(0)
    while tokens and tokens[0] in PALABRAS_RELLENO_INICIAL:
        if tokens[0] == "de" and len(tokens) >= 2 and tokens[1] == "ce":
            break
        tokens.pop(0)
    while tokens and tokens[-1] in {"por", "favor"}:
        tokens.pop()

    limpio = " ".join(tokens)
    m_plat_op = _RE_PLAT_EN_OPERA.match(limpio)
    if m_plat_op:
        limpio = _normalizar_plataforma(m_plat_op.group(1))
    else:
        limpio = EQUIVALENCIAS_FONETICAS.get(limpio, limpio)
    return limpio, forzar_nueva, preferir_carpeta, es_solo_ventana


def _extraer_texto_crudo_tras_activacion(oido: str, frase_post_norm: str) -> str:
    """Recupera las palabras originales (con tildes y ñ) correspondientes a frase_post_norm."""
    raw_words = str(oido).strip().split()
    target_count = len(frase_post_norm.split())
    if not raw_words or target_count <= 0:
        return frase_post_norm
    acum = 0
    inicio = len(raw_words)
    for idx in range(len(raw_words) - 1, -1, -1):
        sub_count = len(normalizar(raw_words[idx]).split())
        acum += sub_count
        inicio = idx
        if acum >= target_count:
            break
    crudo = " ".join(raw_words[inicio:]).strip()
    return crudo or frase_post_norm


def _normalizar_plataforma(texto: str) -> str:
    p = normalizar(texto)
    if p in ("whatsapp", "wsp", "wasap", "guasap", "whats", "guasa", "wasa", "whats app"):
        return "whatsapp"
    if p in ("discord", "dc", "discor", "de ce"):
        return "discord"
    if p in ("instagram", "ig", "insta", "i ge"):
        return "instagram"
    return p


def _extraer_segmento_crudo(texto_crudo: str, segmento_norm: str, preferir_final: bool = False) -> str:
    """Recupera el tramo original con tildes/ñ que normaliza al segmento indicado."""
    objetivo_toks = normalizar(segmento_norm).split()
    raw_toks = texto_crudo.strip().split()
    if not objetivo_toks or not raw_toks:
        return segmento_norm
    mapa: list[tuple[str, int]] = []
    for idx, word in enumerate(raw_toks):
        for sub in normalizar(word).split():
            mapa.append((sub, idx))
    n = len(objetivo_toks)
    coincidencias = [
        i for i in range(len(mapa) - n + 1)
        if all(mapa[i + j][0] == objetivo_toks[j] for j in range(n))
    ]
    if not coincidencias:
        return segmento_norm
    pos = coincidencias[-1] if preferir_final else coincidencias[0]
    ini_raw = mapa[pos][1]
    fin_raw = mapa[pos + n - 1][1]
    return " ".join(raw_toks[ini_raw : fin_raw + 1]).strip() or segmento_norm


def _parsear_mensajeria(verbo: str, resto: str, frase_cruda: str | None = None) -> dict | None:
    """Interpreta dictado universal, envío/borrado, apertura de chats y mensajes directos."""
    if verbo in ("borra", "borrar") and any(k in resto for k in ("escrito", "texto", "mensaje")):
        return {"accion": "dictado_borrar"}

    if verbo in ("presiona", "pulsa") and "enter" in resto:
        return {"accion": "dictado_enviar"}

    if verbo in VERBOS_ABRIR and resto:
        m_chat = _RE_CHAT_ABRIR.match(resto)
        if m_chat:
            cuerpo_chat = m_chat.group(1).strip()
            plat_chat = "whatsapp"
            m_plat = _RE_EN_PLAT_FINAL.match(cuerpo_chat)
            if m_plat:
                cuerpo_chat = m_plat.group(1).strip()
                plat_chat = _normalizar_plataforma(m_plat.group(2))
            if cuerpo_chat:
                return {"accion": "chat_abrir", "contacto": cuerpo_chat, "plataforma": plat_chat}

    if verbo in ("manda", "mandar", "mandale", "envia", "enviar", "enviale"):
        if not resto or resto in ("eso", "esto", "mensaje", "el mensaje", "ya"):
            return {"accion": "dictado_enviar"}

    if verbo not in _VERBOS_MENSAJERIA_ENVIO or not resto:
        return None

    # 1. Extraer y limpiar primero modificadores finales ("por favor", "y mandalo", "en/por <plataforma>")
    cuerpo = resto.strip()
    if cuerpo.endswith(" por favor"):
        cuerpo = cuerpo[:-len(" por favor")].strip()

    forzar_enviar = False
    m_suf_env = _RE_SUFIJO_ENVIAR.search(cuerpo)
    if m_suf_env:
        cuerpo = cuerpo[:m_suf_env.start()].strip()
        forzar_enviar = True

    plat_mencionada: str | None = None
    m_plat_fin = _RE_EN_PLAT_FINAL.match(cuerpo)
    if m_plat_fin:
        cuerpo = m_plat_fin.group(1).strip()
        plat_mencionada = _normalizar_plataforma(m_plat_fin.group(2))

    m_suf_env2 = _RE_SUFIJO_ENVIAR.search(cuerpo)
    if m_suf_env2:
        cuerpo = cuerpo[:m_suf_env2.start()].strip()
        forzar_enviar = True

    if not cuerpo:
        return None

    plataforma = plat_mencionada or "whatsapp"
    es_dictado_puro = verbo in ("escribe", "escribir", "escribeme", "dicta", "dictar")
    enviar = (not es_dictado_puro) or forzar_enviar

    def _con_crudo(seg_norm: str, preferir_final: bool = False) -> str:
        return _extraer_segmento_crudo(frase_cruda, seg_norm, preferir_final=preferir_final) if frase_cruda else seg_norm

    if verbo in ("dicta", "dictar"):
        return {"accion": "dictado_escribir", "texto": _con_crudo(resto, preferir_final=True)}

    # 2. Forma explícita "<mensaje> en [el] chat de <contacto>"
    m_chat_txt = _RE_EN_EL_CHAT.match(cuerpo)
    if m_chat_txt:
        msg_norm, contacto = m_chat_txt.group(1).strip(), m_chat_txt.group(2).strip()
        if msg_norm and contacto:
            return {
                "accion": "mensajeria_enviar",
                "contacto": contacto,
                "plataforma": plataforma,
                "mensaje": _con_crudo(msg_norm),
                "enviar": enviar,
            }

    # 3. Forma "<verbo> [un mensaje] a <contacto> ..." (cuando "a" viene tras el verbo/objeto)
    m_inicio = _RE_MSG_A_INICIO.match(cuerpo)
    if m_inicio:
        despues_a = m_inicio.group(1).strip()
        contacto = ""
        msg_norm = ""

        m_sep = _RE_QUE_DIGA.match(despues_a)
        if m_sep:
            lado_c, msg_norm = m_sep.group(1).strip(), m_sep.group(2).strip()
            m_plat_c = _RE_EN_PLAT_FINAL.match(lado_c)
            if m_plat_c:
                contacto = m_plat_c.group(1).strip()
                plataforma = _normalizar_plataforma(m_plat_c.group(2))
            else:
                contacto = lado_c
        else:
            m_pm = _RE_PLAT_EN_MEDIO.match(despues_a)
            if m_pm:
                contacto = m_pm.group(1).strip()
                plataforma = _normalizar_plataforma(m_pm.group(2))
                msg_norm = m_pm.group(3).strip()
            else:
                partes = despues_a.split(None, 1)
                if len(partes) == 2:
                    contacto, msg_norm = partes[0], partes[1]
                elif len(partes) == 1 and "mensaje a " in cuerpo:
                    return {"accion": "chat_abrir", "contacto": partes[0], "plataforma": plataforma}

        if contacto and msg_norm:
            return {
                "accion": "mensajeria_enviar",
                "contacto": contacto,
                "plataforma": plataforma,
                "mensaje": _con_crudo(msg_norm, preferir_final=True),
                "enviar": enviar,
            }

    # 4. Forma "<verbo> <mensaje> a <contacto>" (cuando " a " está en el medio)
    if " a " in cuerpo:
        antes_a, despues_a = cuerpo.rsplit(" a ", 1)
        antes_a, despues_a = antes_a.strip(), despues_a.strip()
        if plat_mencionada is None:
            m_plat_mid = _RE_EN_PLAT_FINAL.match(antes_a)
            if m_plat_mid:
                antes_a = m_plat_mid.group(1).strip()
                plataforma = _normalizar_plataforma(m_plat_mid.group(2))
        if antes_a and despues_a and despues_a not in _NO_CONTACTOS_A:
            return {
                "accion": "mensajeria_enviar",
                "contacto": despues_a,
                "plataforma": plataforma,
                "mensaje": _con_crudo(antes_a),
                "enviar": enviar,
            }

    # 5. Sin contacto: dictado universal ("escribe ...") o envío directo al chat actual ("manda hola [en wsp]")
    if es_dictado_puro and plat_mencionada is None:
        return {"accion": "dictado_escribir", "texto": _con_crudo(resto, preferir_final=True)}

    return {
        "accion": "mensajeria_chat_actual",
        "plataforma": plat_mencionada,
        "mensaje": _con_crudo(cuerpo),
        "enviar": enviar,
    }


def _detectar_navegador_en_texto(texto_norm: str) -> str | None:
    for nav_id, patron in _NAV_PATRONES:
        if patron.search(texto_norm):
            return nav_id
    return None


def _es_objetivo_pestana_generico(obj_limpio: str) -> bool:
    if not obj_limpio or _RE_SOLO_NAV.match(obj_limpio):
        return True
    return all(
        tok in _PALABRAS_PESTANA_GENERICA or tok in UNIDADES_ES or tok in DECENAS_ES or tok.isdigit()
        for tok in obj_limpio.split()
    )


def _parsear_pestana(verbo: str, tokens: list[str], t: str) -> dict | None:
    """Detecta cierre (genérico o por nombre), apertura o reapertura de pestañas de navegador."""
    if not any(w in tokens[1:] for w in ("pestana", "pestanas")):
        if verbo in VERBOS_CERRAR and len(tokens) > 1:
            m_en_nav = _RE_CERRAR_EN_NAV.match(" ".join(tokens[1:]))
            if m_en_nav and _RE_SOLO_NAV.match(m_en_nav.group(2).strip()):
                nav = _detectar_navegador_en_texto(m_en_nav.group(2).strip())
                objetivo, _, _, _ = _limpiar_objetivo(m_en_nav.group(1).strip())
                if objetivo and nav:
                    return {"accion": "pestana_cerrar_nombre", "objetivo": objetivo, "navegador": nav}
        return None

    navegador = _detectar_navegador_en_texto(t)
    resto_str = " ".join(tokens[1:])

    if verbo in VERBOS_CERRAR:
        m_obj = _RE_PESTANA_OBJ.search(resto_str)
        if m_obj:
            cuerpo_obj = m_obj.group(1).strip()
            nav_especifico: str | None = None
            m_solo_prep_nav = _RE_PREP_NAV_SOLO.match(cuerpo_obj)
            if m_solo_prep_nav and _RE_SOLO_NAV.match(m_solo_prep_nav.group(1).strip()):
                cuerpo_obj = ""
            else:
                m_suf = _RE_CERRAR_OBJ_NAV.match(cuerpo_obj)
                if m_suf and _RE_SOLO_NAV.match(m_suf.group(2).strip()):
                    nav_especifico = _detectar_navegador_en_texto(m_suf.group(2).strip())
                    cuerpo_obj = m_suf.group(1).strip()

            obj_limpio, _, _, _ = _limpiar_objetivo(cuerpo_obj)
            if not _es_objetivo_pestana_generico(obj_limpio):
                return {"accion": "pestana_cerrar_nombre", "objetivo": obj_limpio, "navegador": nav_especifico}

        n = parsear_numero_espanol(resto_str)
        cantidad = max(1, min(10, n if n is not None else 1))
        return {"accion": "pestana_cerrar", "cantidad": cantidad, "navegador": navegador}

    if verbo in ("reabre", "reabrir") or (verbo == "vuelve" and "abrir" in tokens[1:]):
        return {"accion": "pestana_reabrir", "navegador": navegador}

    if verbo in ("abre", "abreme", "abrir", "habre", "habreme") and (
        "nueva" in tokens or not _RE_PESTANA_DE_SITIO.search(t)
    ):
        return {"accion": "pestana_nueva", "navegador": navegador}

    return None


def parsear_comando_jarvis(frase_post_jarvis: str, frase_cruda: str | None = None) -> dict | None:
    """Interpreta volumen, energía, pestañas, mensajería, apertura o cierre tras Jarvis."""
    t = normalizar(frase_post_jarvis)
    if not t:
        return None
    tokens = t.split()

    saltados = 0
    while len(tokens) >= 2 and tokens[0] == "por" and tokens[1] == "favor":
        tokens = tokens[2:]
        saltados += 2

    if tokens and tokens[0] in RELLENO_PRE_VERBO:
        for k in (1, 2):
            if k < len(tokens) and all(tok in RELLENO_PRE_VERBO for tok in tokens[:k]):
                cand = tokens[k]
                if cand in VERBOS_COMANDO or (
                    k + 1 < len(tokens) and cand in ("abre", "cierra") and tokens[k + 1] == "me"
                ):
                    tokens = tokens[k:]
                    saltados += k
                    break

    if not tokens:
        return None

    if saltados > 0 and frase_cruda:
        raw_split = frase_cruda.strip().split()
        if len(raw_split) > len(tokens):
            frase_cruda = " ".join(raw_split[-len(tokens):])

    # Manejo de formas separadas ("abre me" / "cierra me")
    if len(tokens) >= 2 and tokens[0] in ("abre", "cierra") and tokens[1] == "me":
        tokens = [tokens[0] + "me"] + tokens[2:]

    verbo = tokens[0]
    resto = " ".join(tokens[1:]).strip()

    if verbo == "con" and resto.startswith(("el volumen", "volumen", "el sonido", "sonido", "el audio", "audio")):
        verbo = "pon"

    # 1. Comandos de silencio y volumen
    if verbo in ("silencia", "silencio", "mute", "mutea"):
        return {"accion": "volumen_mute", "estado": True}
    if verbo == "desmutea" or (verbo in ("quita", "desactiva") and "silencio" in resto):
        return {"accion": "volumen_mute", "estado": False}
    if verbo == "activa" and any(w in tokens for w in ("sonido", "audio", "volumen")):
        return {"accion": "volumen_mute", "estado": False}

    idx_audio = next((i for i, tok in enumerate(tokens) if tok in ("volumen", "sonido", "audio")), -1)
    if idx_audio >= 0:
        sin_vol = " ".join(
            tok for tok in tokens[1:]
            if tok not in {"el", "la", "volumen", "sonido", "audio", "en", "a", "al"}
        )
        nivel = parsear_numero_espanol(sin_vol)
        es_fijar = (
            any(tok in ("a", "al", "en") for tok in tokens[idx_audio + 1:])
            or "por ciento" in t
            or "porciento" in t
            or any(k in t for k in ("maximo", "minimo", "mitad", "medio", "tope"))
        )
        if verbo in ("sube", "subele", "subo", "aumenta", "incrementa"):
            if es_fijar and nivel is not None:
                return {"accion": "volumen_fijar", "nivel": nivel}
            return {"accion": "volumen_delta", "delta": nivel if nivel is not None else 10}
        if verbo in ("baja", "bajale", "reduce", "disminuye"):
            if es_fijar and nivel is not None:
                return {"accion": "volumen_fijar", "nivel": nivel}
            return {"accion": "volumen_delta", "delta": -(nivel if nivel is not None else 10)}
        if verbo in ("pon", "ponme", "ponle", "pone", "ponlo", "ajusta", "deja", "dejalo", "cambia", "fija", "coloca", "volumen", "sonido", "audio"):
            if nivel is not None:
                return {"accion": "volumen_fijar", "nivel": nivel}
            if verbo in ("pon", "ponme", "ponle", "pone") and any(w in tokens for w in ("sonido", "audio")):
                return {"accion": "volumen_mute", "estado": False}

    if verbo in ("dejalo", "ponlo") and ("por ciento" in t or "porciento" in t):
        nivel_corto = parsear_numero_espanol(resto)
        if nivel_corto is not None:
            return {"accion": "volumen_fijar", "nivel": nivel_corto}

    # 2. Comandos de energía del equipo y pantalla
    if verbo in VERBOS_ENERGIA:
        tokens_resto = set(resto.split())
        if verbo in ("cancela", "cancelar", "deten") and (
            not resto or bool(tokens_resto & {"apagado", "reinicio", "apagar", "reiniciar", "cierre", "todo"})
        ):
            return {"accion": "energia_cancelar"}
        if verbo in ("suspende", "suspender", "suspendeme", "apaga", "apagar", "apagame") and (
            tokens_resto & {"pantalla", "monitor"}
        ):
            return {"accion": "energia_pantalla"}
        objetivos_pc = {
            "pc", "equipo", "computador", "computadora", "ordenador",
            "dispositivo", "sistema", "maquina", "todo", "windows",
        }
        resto_limpio = [tok for tok in resto.split() if tok not in {"el", "la", "mi", "este", "por", "favor"}]
        if not resto_limpio or any(tok in objetivos_pc for tok in resto_limpio):
            if verbo in ("apaga", "apagar", "apagame"):
                return {"accion": "energia_apagar"}
            if verbo in ("reinicia", "reiniciar", "reiniciame", "reinicie"):
                return {"accion": "energia_reiniciar"}
            if verbo in ("suspende", "suspender", "suspendeme"):
                return {"accion": "energia_suspender"}

    # 3. Búsqueda web y YouTube (canal directo, último episodio/video y búsqueda general)
    if (verbo in VERBOS_BUSCAR or verbo in VERBOS_ABRIR) and resto:
        canal_yt = _parsear_canal_youtube(verbo, resto)
        if canal_yt:
            return canal_yt

    if verbo in VERBOS_BUSCAR and resto:
        busq = _parsear_busqueda_web(resto)
        if busq:
            return busq

    # 3b. Pestañas de navegador (antes de abrir/cerrar aplicación)
    pestana_cmd = _parsear_pestana(verbo, tokens, t)
    if pestana_cmd:
        return pestana_cmd

    # 3c. Mensajería y dictado por voz
    msg_cmd = _parsear_mensajeria(verbo, resto, frase_cruda)
    if msg_cmd:
        return msg_cmd

    # 4. Comandos de apertura, navegación y cierre
    if verbo in VERBOS_ABRIR and resto:
        es_nav = verbo in VERBOS_NAVEGACION
        objetivo, forzar_nueva, preferir_carpeta, es_solo_ventana = _limpiar_objetivo(resto, permitir_prep_a=es_nav)
        if objetivo:
            return {
                "accion": "abrir",
                "objetivo": objetivo,
                "forzar_nueva": forzar_nueva,
                "preferir_carpeta": preferir_carpeta,
                "es_navegacion": es_nav,
                "es_solo_ventana": es_solo_ventana,
            }

    if verbo in VERBOS_CERRAR and resto:
        objetivo, _, preferir_carpeta, _ = _limpiar_objetivo(resto)
        if objetivo:
            return {
                "accion": "cerrar",
                "objetivo": objetivo,
                "preferir_carpeta": preferir_carpeta,
            }

    return None


def _resolver_entrada_abrir(objetivo: str, cfg: dict, preferir_carpeta: bool) -> dict | None:
    entrada = resolver_ruta_hablada(objetivo) if (" punto " in objetivo or objetivo.startswith("punto ")) else None
    if not entrada:
        entrada = buscar_en_indice(objetivo, cfg["indice"], preferir_carpeta)
    if not entrada:
        entrada = resolver_ruta_hablada(objetivo) or buscar_en_disco_dinamico(objetivo, preferir_carpeta)
        if entrada:
            cfg["indice"].append(entrada)
    return entrada


def _ejecutar_abrir_uno(objetivo: str, entrada: dict, forzar_nueva: bool) -> str:
    nombre = entrada["nombre"]
    if not forzar_nueva:
        ventana = buscar_ventana_abierta(entrada, objetivo)
        if ventana:
            enfocar_ventana(ventana["hwnd"])
            return f"{nombre} ya estaba abierto, te lo muestro en pantalla"
        abrir_objetivo(entrada["comando"])
        return f"Abriendo {nombre}"
    abrir_objetivo(entrada["comando"])
    return f"Abriendo otra ventana de {nombre}"


def _ejecutar_cerrar_uno(objetivo: str, entrada: dict | None) -> str:
    nombre = entrada["nombre"] if entrada else objetivo
    proc = entrada.get("proceso", "") if entrada else ""
    tipo = entrada.get("tipo", "app") if entrada else "app"
    obj_norm = normalizar(EQUIVALENCIAS_FONETICAS.get(normalizar(objetivo), objetivo))
    es_nav_objetivo = obj_norm in (
        "opera", "opera gx", "navegador opera", "navegador opera gx",
        "chrome", "google chrome", "navegador google",
        "brave", "navegador brave", "edge", "microsoft edge",
    )

    if tipo == "carpeta" or proc.lower() == "explorer.exe" or obj_norm in (
        "explorador", "explorador de archivos", "archivos", "este equipo", "este dispositivo", "mi pc"
    ):
        nombre_carpeta = nombre if entrada else objetivo.title()
        if cerrar_ventanas_explorador(objetivo):
            return f"Cerrando {nombre_carpeta}"
        return f"Lo siento, no puedo cerrar {nombre_carpeta} porque no está abierto"

    if not proc:
        ventana = buscar_ventana_abierta(entrada, objetivo, excluir_navegadores=not es_nav_objetivo)
        if ventana:
            proc = ventana["proceso"]
        else:
            proc = buscar_proceso_activo_por_objetivo(objetivo)
            if proc.lower() in NAVEGADORES_VENTANA and not es_nav_objetivo:
                proc = ""

    if not proc:
        return cerrar_pestana_por_nombre(objetivo)

    estado = cerrar_proceso_detallado(proc)
    if estado == "protegido":
        return f"No puedo cerrar {nombre} por seguridad del sistema"
    if estado == "sin_permisos":
        return f"No tengo permisos de administrador para cerrar {nombre}"
    if estado == "cerrado":
        return f"Cerrando {nombre}"
    return f"Lo siento, no puedo cerrar {nombre} porque no está abierto"


def _clic_uia_barra_opera(hwnd: int, nombre_panel: str) -> bool:
    """Busca botón/checkbox/item de barra lateral (Left <= winLeft + 65) en Opera GX vía UIA."""
    safe = nombre_panel.replace("'", "''")
    script = (
        "Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes;"
        f"$win=[System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]{int(hwnd)});"
        "if($null -eq $win){exit 1};"
        "$winRect=$win.Current.BoundingRectangle;"
        "$maxLeft=$winRect.Left + 65;"
        "$cBtn=New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::Button);"
        "$cChk=New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::CheckBox);"
        "$cMenu=New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::MenuItem);"
        "$cList=New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::ListItem);"
        "$cond=New-Object System.Windows.Automation.OrCondition([System.Windows.Automation.Condition[]]@($cBtn,$cChk,$cMenu,$cList));"
        "$els=$win.FindAll([System.Windows.Automation.TreeScope]::Descendants,$cond);"
        "foreach($el in $els){"
        "$r=$el.Current.BoundingRectangle;"
        "if($r.IsEmpty -or $r.Width -le 0 -or $r.Height -le 0 -or $r.Left -gt $maxLeft){continue};"
        "$n=[string]$el.Current.Name;"
        f"if($n -imatch '{safe}'){{"
        "try{$el.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke(); Write-Output 'INVOKED'; exit 0}catch{};"
        "$cx=[int]($r.Left+$r.Width/2); $cy=[int]($r.Top+$r.Height/2);"
        "Write-Output \"CLICK $cx $cy\"; exit 0"
        "}}"
    )
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=3.5, creationflags=CREATE_NO_WINDOW,
        )
        out = (proc.stdout or "").strip()
        if proc.returncode == 0 and out == "INVOKED":
            return True
        if proc.returncode == 0 and out.startswith("CLICK "):
            partes = out.split()
            if len(partes) == 3:
                hacer_clic_izquierdo(int(partes[1]), int(partes[2]))
                return True
    except Exception:
        pass
    return False


def _obtener_rect_ventana(hwnd: int) -> tuple[int, int, int, int] | None:
    rect = wintypes.RECT()
    if ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return int(rect.left), int(rect.top), int(rect.right), int(rect.bottom)
    return None


def abrir_barra_lateral_opera(plataforma: str, cfg: dict) -> tuple[bool, str]:
    """Abre WhatsApp, Discord o Instagram desde la barra lateral izquierda de Opera GX."""
    habilitar_dpi_aware()
    plat = _normalizar_plataforma(plataforma)
    etiquetas = {"whatsapp": "WhatsApp", "discord": "Discord", "instagram": "Instagram"}
    etiqueta = etiquetas.get(plat, plat.title())
    urls_respaldo = {
        "whatsapp": "https://web.whatsapp.com",
        "discord": "https://discord.com/app",
        "instagram": "https://www.instagram.com/direct/inbox/",
    }
    opera_exe = r"C:\Users\danie\AppData\Local\Programs\Opera GX\opera.exe"

    def _buscar_opera_hwnd() -> int | None:
        for v in listar_ventanas_visibles():
            if v["proceso"].lower() == "opera.exe" and v["clase"] not in ("Progman", "Shell_TrayWnd"):
                return v["hwnd"]
        return None

    hwnd = _buscar_opera_hwnd()
    if hwnd is None and os.path.exists(opera_exe):
        abrir_objetivo(opera_exe)
        time.sleep(2.0)
        hwnd = _buscar_opera_hwnd()

    if hwnd is not None:
        enfocar_ventana(hwnd)
        time.sleep(0.15)
        if _clic_uia_barra_opera(hwnd, etiqueta):
            return True, f"Abriendo {etiqueta} en Opera GX"

        coords_cfg = cfg.get("barra_lateral_opera", {})
        defaults = {"whatsapp": [18, 0.432], "discord": [18, 0.464], "instagram": [18, 0.495]}
        dx, dy = coords_cfg.get(plat, defaults.get(plat, [18, 0.432]))
        rect = _obtener_rect_ventana(hwnd)
        if rect is not None:
            left, top, right, bottom = rect
            width = max(1, right - left)
            height = max(1, bottom - top)
            dx_f, dy_f = float(dx), float(dy)
            off_x = int(round(width * dx_f)) if 0.0 < dx_f < 1.0 else int(round(dx_f))
            off_y = int(round(height * dy_f)) if 0.0 < dy_f < 1.0 else int(round(dy_f))
            hacer_clic_izquierdo(left + off_x, top + off_y)
            return True, f"Abriendo {etiqueta} en Opera GX"

    if plat in urls_respaldo:
        abrir_url_en_navegador(urls_respaldo[plat], "opera")
    return False, f"Abriendo {etiqueta}"


def _abrir_plataforma_mensajeria(plataforma: str, cfg: dict) -> tuple[bool, str]:
    """Enfoca o abre WhatsApp, Discord o Instagram usando la barra lateral de Opera GX."""
    plat = _normalizar_plataforma(plataforma)
    if plat in ("whatsapp", "discord", "instagram"):
        return abrir_barra_lateral_opera(plat, cfg)
    return False, ""


def _abrir_chat_contacto(contacto: str, plataforma: str, cfg: dict, mensaje_directo: str = "") -> tuple[str, bool]:
    """Abre un chat específico en la barra lateral de Opera GX y devuelve (respuesta, uso_url_directa)."""
    plat = _normalizar_plataforma(plataforma)
    if plat == "instagram":
        abrir_barra_lateral_opera("instagram", cfg)
        return "Abriendo mensajes de Instagram. Selecciona el chat y di Jarvis escribe", True

    if plat == "discord":
        abrir_barra_lateral_opera("discord", cfg)
        time.sleep(0.8)
        enviar_busqueda_discord()
        time.sleep(0.25)
        copiar_al_portapapeles(contacto)
        enviar_pegar()
        time.sleep(0.7)
        enviar_enter()
        return f"Abriendo chat de {contacto} en Discord", False

    # WhatsApp
    contactos_wa = cfg.get("contactos_whatsapp", {})
    tel = contactos_wa.get(normalizar(contacto), "")
    if tel:
        tel_limpio = _RE_NO_DIGITS.sub("", tel).lstrip("+")
        url = f"https://web.whatsapp.com/send?phone={urllib.parse.quote_plus(tel_limpio)}"
        if mensaje_directo:
            url += f"&text={urllib.parse.quote_plus(mensaje_directo)}"
        abrir_url_en_navegador(url, "opera")
        return f"Abriendo chat de {contacto} en WhatsApp", True

    abrir_barra_lateral_opera("whatsapp", cfg)
    time.sleep(0.8)
    enviar_busqueda_whatsapp()
    time.sleep(0.4)
    copiar_al_portapapeles(contacto)
    enviar_pegar()
    time.sleep(0.7)
    enviar_enter()
    return f"Abriendo chat de {contacto} en WhatsApp", False


def _enfocar_navegador_para_pestana(navegador: str | None) -> None:
    """Enfoca el navegador indicado, o mantiene el activo / busca uno abierto si no se indicó."""
    proc_mapa = {
        "opera": "opera.exe",
        "chrome": "chrome.exe",
        "edge": "msedge.exe",
        "brave": "brave.exe",
    }
    ventanas = listar_ventanas_visibles()
    objetivo_proc = proc_mapa.get(navegador or "", "")

    if objetivo_proc:
        for v in ventanas:
            if v["proceso"].lower() == objetivo_proc and v["clase"] not in ("Progman", "Shell_TrayWnd"):
                enfocar_ventana(v["hwnd"])
                time.sleep(0.15)
                return
        return

    try:
        user32 = ctypes.windll.user32
        fg_hwnd = user32.GetForegroundWindow()
        if fg_hwnd:
            fg_pid = wintypes.DWORD(0)
            user32.GetWindowThreadProcessId(fg_hwnd, ctypes.byref(fg_pid))
            fg_proc = _obtener_proceso_de_pid(fg_pid.value).lower()
            if fg_proc in NAVEGADORES_VENTANA:
                return
    except Exception:
        pass

    for v in ventanas:
        if v["proceso"].lower() in NAVEGADORES_VENTANA and v["clase"] not in ("Progman", "Shell_TrayWnd"):
            enfocar_ventana(v["hwnd"])
            time.sleep(0.15)
            return


def ejecutar_accion(parsed: dict, cfg: dict) -> str:
    accion = parsed["accion"]

    if accion == "pestana_cerrar_nombre":
        return cerrar_pestana_por_nombre(parsed["objetivo"], parsed.get("navegador"))

    if accion == "pestana_cerrar":
        _enfocar_navegador_para_pestana(parsed.get("navegador"))
        cantidad = max(1, min(10, int(parsed.get("cantidad", 1))))
        for i in range(cantidad):
            if i > 0:
                time.sleep(0.15)
            enviar_cerrar_pestana()
        return "Cerrando pestaña" if cantidad == 1 else f"Cerrando {cantidad} pestañas"

    if accion == "pestana_nueva":
        _enfocar_navegador_para_pestana(parsed.get("navegador"))
        enviar_nueva_pestana()
        return "Abriendo nueva pestaña"

    if accion == "pestana_reabrir":
        _enfocar_navegador_para_pestana(parsed.get("navegador"))
        enviar_reabrir_pestana()
        return "Reabriendo última pestaña"

    if accion == "dictado_escribir":
        copiar_al_portapapeles(parsed["texto"])
        enviar_pegar()
        return "Listo, escrito"

    if accion == "dictado_enviar":
        enviar_enter()
        return "Mensaje enviado"

    if accion == "dictado_borrar":
        enviar_seleccionar_y_borrar()
        return "Texto borrado"

    if accion == "chat_abrir" or accion == "mensajeria_chat":
        resp, _ = _abrir_chat_contacto(parsed["contacto"], parsed.get("plataforma", "whatsapp"), cfg)
        return resp

    if accion == "mensajeria_abrir":
        _, resp_plat = _abrir_plataforma_mensajeria(parsed.get("plataforma", "whatsapp"), cfg)
        return resp_plat or "No pude abrir la plataforma de mensajería"

    if accion == "responder":
        return str(parsed.get("texto", "")).strip()

    if accion == "ignorar":
        return ""

    if accion == "mensajeria_chat_actual":
        plataforma = parsed.get("plataforma")
        mensaje = parsed["mensaje"]
        enviar = parsed.get("enviar", True)
        if plataforma:
            _abrir_plataforma_mensajeria(plataforma, cfg)
            time.sleep(0.35)
        copiar_al_portapapeles(mensaje)
        enviar_pegar()
        if enviar:
            time.sleep(0.15)
            enviar_enter()
            return f"Mensaje enviado: {mensaje}"
        return f"Mensaje escrito: {mensaje}"

    if accion == "mensajeria_enviar":
        contacto = parsed["contacto"]
        plataforma = parsed["plataforma"]
        mensaje = parsed["mensaje"]
        enviar = parsed["enviar"]
        resp_chat, url_directa = _abrir_chat_contacto(contacto, plataforma, cfg, mensaje_directo=mensaje)
        if _normalizar_plataforma(plataforma) == "instagram":
            return resp_chat
        if url_directa:
            return f"Mensaje listo en WhatsApp para {contacto}" if enviar else f"Mensaje escrito para {contacto}"
        time.sleep(0.5)
        copiar_al_portapapeles(mensaje)
        enviar_pegar()
        if enviar:
            time.sleep(0.15)
            enviar_enter()
            return f"Mensaje enviado a {contacto}"
        return f"Mensaje escrito para {contacto}"

    if accion == "energia_apagar":
        subprocess.run(["shutdown", "/s", "/t", "10"], capture_output=True, text=True, creationflags=CREATE_NO_WINDOW)
        return "Apagando el equipo en 10 segundos. Di Jarvis cancela apagado para detenerlo"

    if accion == "energia_reiniciar":
        subprocess.run(["shutdown", "/r", "/t", "10"], capture_output=True, text=True, creationflags=CREATE_NO_WINDOW)
        return "Reiniciando el equipo en 10 segundos. Di Jarvis cancela reinicio para detenerlo"

    if accion == "energia_cancelar":
        res = subprocess.run(["shutdown", "/a"], capture_output=True, text=True, creationflags=CREATE_NO_WINDOW)
        return "Apagado cancelado" if res.returncode == 0 else "No había ningún apagado programado"

    if accion == "energia_pantalla":
        _programar_tarea(1.5, _apagar_monitor)
        return "Suspendiendo pantalla"

    if accion == "energia_suspender":
        _programar_tarea(2.0, _suspender_equipo)
        return "Suspendiendo el equipo"

    if accion == "youtube_canal":
        canal = parsed["canal"]
        url = resolver_url_canal_youtube(canal)
        abrir_url_en_navegador(url, "opera")
        return f"Entrando al canal de {canal} en YouTube"

    if accion == "youtube_ultimo":
        tema = parsed["tema"]
        q = urllib.parse.quote_plus(tema)
        url = f"https://www.youtube.com/results?search_query={q}&sp=CAI%3D"
        abrir_url_en_navegador(url, "opera")
        return f"Buscando lo más reciente de {tema} en YouTube"

    if accion == "buscar_web":
        consulta = parsed["consulta"]
        destino = parsed["destino"]
        nombre_destino = parsed["nombre_destino"]
        q = urllib.parse.quote_plus(consulta)
        if destino == "youtube":
            url = f"https://www.youtube.com/results?search_query={q}"
        else:
            url = f"https://www.google.com/search?q={q}"
        abrir_url_en_navegador(url, destino)
        return f"Buscando {consulta} en {nombre_destino}"

    if accion == "volumen_mute":
        estado = parsed["estado"]
        silenciar_volumen(estado)
        return "Sonido silenciado" if estado else "Sonido activado"

    if accion == "volumen_fijar":
        nivel = fijar_volumen(parsed["nivel"])
        return f"Volumen al {nivel} por ciento"

    if accion == "volumen_delta":
        nuevo = cambiar_volumen(parsed["delta"])
        return f"Volumen al {nuevo} por ciento"

    objetivo = parsed["objetivo"]
    preferir_carpeta = parsed.get("preferir_carpeta", False)

    if accion == "ventana":
        ok, msg = buscar_y_enfocar_ventana_o_pestana(objetivo)
        return msg if ok else f"No encontré ninguna ventana abierta de {objetivo}"

    if accion == "abrir":
        if parsed.get("es_solo_ventana"):
            ok, msg = buscar_y_enfocar_ventana_o_pestana(objetivo)
            return msg if ok else f"No encontré ninguna ventana abierta de {objetivo}"

        if _normalizar_plataforma(objetivo) in ("whatsapp", "discord", "instagram") and not parsed.get("forzar_nueva"):
            _, resp_plat = _abrir_plataforma_mensajeria(objetivo, cfg)
            if resp_plat:
                return resp_plat

        if parsed.get("es_navegacion") and not parsed.get("forzar_nueva"):
            ok, msg = buscar_y_enfocar_ventana_o_pestana(objetivo)
            if ok:
                return msg

        entrada = _resolver_entrada_abrir(objetivo, cfg, preferir_carpeta)
        if not entrada and not parsed.get("es_navegacion") and not parsed.get("forzar_nueva"):
            ok, msg = buscar_y_enfocar_ventana_o_pestana(objetivo)
            if ok:
                return msg

        if not entrada and " y " in objetivo:
            partes = [_limpiar_objetivo(p)[0] for p in objetivo.split(" y ") if p.strip()]
            resueltas = [(p, _resolver_entrada_abrir(p, cfg, preferir_carpeta)) for p in partes if p]
            if len(resueltas) >= 2 and all(ent is not None for _, ent in resueltas):
                return "; ".join(_ejecutar_abrir_uno(p, ent, parsed.get("forzar_nueva", False)) for p, ent in resueltas)

        if not entrada:
            return f"No encontré {objetivo}"

        return _ejecutar_abrir_uno(objetivo, entrada, parsed.get("forzar_nueva", False))

    entrada = buscar_en_indice(objetivo, cfg["indice"], preferir_carpeta)
    if accion == "cerrar":
        if not entrada and " y " in objetivo:
            partes = [_limpiar_objetivo(p)[0] for p in objetivo.split(" y ") if p.strip()]
            resueltas = [(p, buscar_en_indice(p, cfg["indice"], preferir_carpeta)) for p in partes if p]
            if len(resueltas) >= 2 and all(ent is not None for _, ent in resueltas):
                return "; ".join(_ejecutar_cerrar_uno(p, ent) for p, ent in resueltas)
        return _ejecutar_cerrar_uno(objetivo, entrada)

    return ""


def emitir(daemon: bool, payload: dict, texto_plano: str | None = None):
    if daemon:
        print(json.dumps(payload, ensure_ascii=False), flush=True)
    elif texto_plano:
        print(texto_plano, flush=True)


def registrar_diagnostico(oido: str, detalle: str, log_path: Path = LOG_PATH) -> None:
    """Escribe una línea UTF-8 en jarvis.log conservando como máximo LOG_MAX_LINES líneas."""
    if not oido:
        return
    linea = f"[{time.strftime('%H:%M:%S')}] oido={json.dumps(oido, ensure_ascii=False)} -> {detalle}"
    try:
        lineas: list[str] = []
        if log_path.exists():
            lineas = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
        lineas.append(linea)
        if len(lineas) > LOG_MAX_LINES:
            lineas = lineas[-LOG_MAX_LINES:]
        log_path.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    except OSError:
        pass


ACCIONES_PERMITIDAS_QWEN = {
    "abrir", "cerrar", "ventana", "pestana_cerrar", "pestana_cerrar_nombre",
    "pestana_nueva", "pestana_reabrir", "buscar_web", "youtube_canal",
    "youtube_ultimo", "volumen_fijar", "volumen_delta", "volumen_mute",
    "mensajeria_abrir", "mensajeria_chat", "mensajeria_enviar",
    "mensajeria_chat_actual", "dictado_escribir", "dictado_enviar",
    "dictado_borrar", "responder", "ignorar",
}
_RE_QWEN_THINK = re.compile(r"<think>.*?</think>", re.IGNORECASE | re.DOTALL)
_RE_QWEN_FENCE = re.compile(r"```(?:json)?\s*([\s\S]*?)```", re.IGNORECASE)
_DESTINOS_WEB_NOMBRES = {
    "opera": "Opera GX",
    "youtube": "YouTube",
    "chrome": "Google Chrome",
    "brave": "Brave",
    "edge": "Microsoft Edge",
}


def cargar_api_key_qwen(cfg: dict) -> str:
    """Lee la API key desde JARVIS_QWEN_API_KEY o archivo_api_key sin registrarla nunca en logs."""
    env_key = os.environ.get("JARVIS_QWEN_API_KEY", "").strip()
    if env_key and not env_key.startswith("#"):
        return env_key

    ia_cfg = cfg.get("ia_qwen") or {}
    archivo = str(ia_cfg.get("archivo_api_key", "qwen_key.txt")).strip() or "qwen_key.txt"
    ruta = Path(archivo)
    if not ruta.is_absolute():
        ruta = BASE_DIR / ruta
    try:
        if ruta.exists() and ruta.is_file():
            for linea in ruta.read_text(encoding="utf-8", errors="replace").splitlines():
                limpia = linea.strip()
                if limpia and not limpia.startswith("#"):
                    return limpia
    except OSError:
        pass
    return ""


def _resolver_proveedor_qwen(api_key: str, ia_cfg: dict) -> tuple[str, list[str], dict[str, str]]:
    """Selecciona endpoint, lista de modelos (primario + respaldos) y cabeceras HTTP."""
    proveedor = str(ia_cfg.get("proveedor", "auto")).strip().lower() or "auto"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "User-Agent": "JarvisVoiceAssistant/1.0",
    }

    if proveedor == "openrouter" or (proveedor == "auto" and api_key.startswith("sk-or-")):
        url = "https://openrouter.ai/api/v1/chat/completions"
        modelos = ["qwen/qwen3.8-27b:free", "qwen/qwen3-32b:free", "openrouter/free"]
        headers["HTTP-Referer"] = "https://github.com/DanielOomg/Ayudante-a-Voz"
        headers["X-Title"] = "Jarvis Asistente de Voz"
        return url, modelos, headers

    if proveedor == "groq" or (proveedor == "auto" and api_key.startswith("gsk_")):
        url = "https://api.groq.com/openai/v1/chat/completions"
        modelos = ["qwen/qwen3.8-27b", "qwen/qwen3.6-27b", "qwen/qwen3-32b"]
        return url, modelos, headers

    url = str(ia_cfg.get("base_url", "https://api.groq.com/openai/v1/chat/completions")).strip()
    m_prim = str(ia_cfg.get("modelo", "qwen/qwen3.8-27b")).strip() or "qwen/qwen3.8-27b"
    respaldos = ia_cfg.get("modelos_respaldo", ["qwen/qwen3.6-27b", "qwen/qwen3-32b"])
    modelos = [m_prim]
    if isinstance(respaldos, list):
        for m in respaldos:
            ms = str(m).strip()
            if ms and ms not in modelos:
                modelos.append(ms)
    return url, modelos, headers


def _es_texto_seguro_qwen(texto: str, max_len: int = 160) -> bool:
    if not isinstance(texto, str):
        return False
    t = texto.strip()
    if not t or len(t) > max_len:
        return False
    if any(c in t for c in (";", "|", "&", "$", "`", ">", "<", "\n", "\r")):
        return False
    t_norm = normalizar(t)
    if t_norm.startswith(("cmd ", "powershell ", "bash ", "shutdown ", "taskkill ")):
        return False
    return True


def _validar_accion_qwen(data: object) -> dict | None:
    """Valida que la respuesta JSON pertenezca a la lista blanca y tenga parámetros seguros."""
    if not isinstance(data, dict):
        return None
    accion = str(data.get("accion", "")).strip()
    if accion not in ACCIONES_PERMITIDAS_QWEN:
        return None

    if accion in ("ignorar", "dictado_enviar", "dictado_borrar"):
        return {"accion": accion}

    if accion == "responder":
        texto = str(data.get("texto") or data.get("respuesta") or "").strip()
        if not texto:
            return None
        return {"accion": "responder", "texto": texto[:260]}

    if accion in ("abrir", "cerrar", "ventana"):
        raw_obj = str(data.get("objetivo", "")).strip()
        if not _es_texto_seguro_qwen(raw_obj, 120):
            return None
        toks = normalizar(raw_obj).split()
        pref_carp = any(tok in ("carpeta", "directorio", "folder") for tok in toks)
        while toks and toks[0] in PALABRAS_RELLENO_INICIAL:
            if toks[0] == "de" and len(toks) >= 2 and toks[1] == "ce":
                break
            toks.pop(0)
        objetivo = " ".join(toks).strip()
        if not objetivo:
            return None
        out = {"accion": accion, "objetivo": objetivo, "preferir_carpeta": bool(data.get("preferir_carpeta", pref_carp))}
        if accion == "abrir":
            out["forzar_nueva"] = bool(data.get("forzar_nueva", False))
            out["es_navegacion"] = False
            out["es_solo_ventana"] = False
        return out

    if accion in ("pestana_cerrar", "pestana_nueva", "pestana_reabrir"):
        nav_raw = data.get("navegador")
        nav = _detectar_navegador_en_texto(normalizar(str(nav_raw))) if nav_raw else None
        out = {"accion": accion, "navegador": nav}
        if accion == "pestana_cerrar":
            try:
                cant = int(data.get("cantidad", 1))
            except (TypeError, ValueError):
                cant = 1
            out["cantidad"] = max(1, min(10, cant))
        return out

    if accion == "pestana_cerrar_nombre":
        raw_obj = str(data.get("objetivo", "")).strip()
        if not _es_texto_seguro_qwen(raw_obj, 120):
            return None
        nav_raw = data.get("navegador")
        nav = _detectar_navegador_en_texto(normalizar(str(nav_raw))) if nav_raw else None
        return {"accion": "pestana_cerrar_nombre", "objetivo": raw_obj, "navegador": nav}

    if accion == "buscar_web":
        consulta = str(data.get("consulta", "")).strip()
        if not _es_texto_seguro_qwen(consulta, 200):
            return None
        dest_raw = normalizar(str(data.get("destino", "opera")))
        dest = _detectar_navegador_en_texto(dest_raw) or ("youtube" if "youtube" in dest_raw else "opera")
        return {
            "accion": "buscar_web",
            "consulta": consulta,
            "destino": dest,
            "nombre_destino": _DESTINOS_WEB_NOMBRES.get(dest, "Opera GX"),
        }

    if accion == "youtube_canal":
        canal = str(data.get("canal") or data.get("objetivo") or "").strip()
        if not _es_texto_seguro_qwen(canal, 120):
            return None
        return {"accion": "youtube_canal", "canal": canal}

    if accion == "youtube_ultimo":
        tema = str(data.get("tema") or data.get("consulta") or data.get("objetivo") or "").strip()
        if not _es_texto_seguro_qwen(tema, 160):
            return None
        return {"accion": "youtube_ultimo", "tema": tema}

    if accion == "volumen_fijar":
        try:
            nivel = int(data.get("nivel"))
        except (TypeError, ValueError):
            return None
        return {"accion": "volumen_fijar", "nivel": max(0, min(100, nivel))}

    if accion == "volumen_delta":
        try:
            delta = int(data.get("delta"))
        except (TypeError, ValueError):
            return None
        return {"accion": "volumen_delta", "delta": max(-100, min(100, delta))}

    if accion == "volumen_mute":
        return {"accion": "volumen_mute", "estado": bool(data.get("estado", True))}

    if accion == "mensajeria_abrir":
        plat = _normalizar_plataforma(str(data.get("plataforma", "whatsapp")))
        if plat not in ("whatsapp", "discord", "instagram"):
            return None
        return {"accion": "mensajeria_abrir", "plataforma": plat}

    if accion == "mensajeria_chat":
        contacto = str(data.get("contacto", "")).strip()
        if not _es_texto_seguro_qwen(contacto, 100):
            return None
        plat = _normalizar_plataforma(str(data.get("plataforma", "whatsapp"))) or "whatsapp"
        return {"accion": "mensajeria_chat", "contacto": contacto, "plataforma": plat}

    if accion == "mensajeria_enviar":
        contacto = str(data.get("contacto", "")).strip()
        mensaje = str(data.get("mensaje", "")).strip()
        if not _es_texto_seguro_qwen(contacto, 100) or not _es_texto_seguro_qwen(mensaje, 240):
            return None
        plat = _normalizar_plataforma(str(data.get("plataforma", "whatsapp"))) or "whatsapp"
        return {
            "accion": "mensajeria_enviar",
            "contacto": contacto,
            "plataforma": plat,
            "mensaje": mensaje,
            "enviar": bool(data.get("enviar", True)),
        }

    if accion == "mensajeria_chat_actual":
        mensaje = str(data.get("mensaje", "")).strip()
        if not _es_texto_seguro_qwen(mensaje, 240):
            return None
        plat_raw = data.get("plataforma")
        plat = _normalizar_plataforma(str(plat_raw)) if plat_raw else None
        return {
            "accion": "mensajeria_chat_actual",
            "plataforma": plat,
            "mensaje": mensaje,
            "enviar": bool(data.get("enviar", True)),
        }

    if accion == "dictado_escribir":
        texto = str(data.get("texto", "")).strip()
        if not _es_texto_seguro_qwen(texto, 300):
            return None
        return {"accion": "dictado_escribir", "texto": texto}

    return None


def _limpiar_respuesta_qwen(contenido: str) -> dict | None:
    """Elimina etiquetas <think>...</think> y bloques markdown antes de parsear y validar JSON."""
    if not contenido:
        return None
    limpio = _RE_QWEN_THINK.sub("", str(contenido)).strip()
    m_fence = _RE_QWEN_FENCE.search(limpio)
    if m_fence:
        limpio = m_fence.group(1).strip()
    ini = limpio.find("{")
    fin = limpio.rfind("}")
    if ini < 0 or fin < ini:
        return None
    try:
        parsed = json.loads(limpio[ini : fin + 1])
    except json.JSONDecodeError:
        return None
    return _validar_accion_qwen(parsed)


def _resumen_indice_qwen(cfg: dict, limite: int = 50) -> str:
    nombres: list[str] = []
    vistos: set[str] = set()
    ordenadas = sorted(cfg.get("indice", []), key=lambda e: (-int(e.get("prioridad", 60)), e.get("nombre", "")))
    for ent in ordenadas:
        nom = str(ent.get("nombre", "")).strip()
        clave = nom.lower()
        if nom and clave not in vistos:
            vistos.add(clave)
            nombres.append(nom)
            if len(nombres) >= limite:
                break
    return ", ".join(nombres)


def interpretar_con_qwen(frase_post_jarvis: str, cfg: dict) -> dict | None:
    """Respaldo inteligente en la nube con Qwen (solo si el parser local no pudo resolver)."""
    ia_cfg = cfg.get("ia_qwen") or {}
    if not ia_cfg.get("activa", True):
        return None
    frase = " ".join(str(frase_post_jarvis).split()).strip()
    if not frase:
        return None
    api_key = cargar_api_key_qwen(cfg)
    if not api_key:
        return None

    timeout = min(4.5, max(0.5, float(ia_cfg.get("timeout_segundos", 4.5))))
    max_tokens = max(32, min(512, int(ia_cfg.get("max_tokens", 180))))
    url, modelos, headers = _resolver_proveedor_qwen(api_key, ia_cfg)
    apps_disponibles = _resumen_indice_qwen(cfg, limite=50)

    sys_prompt = (
        "Eres el intérprete de comandos de Jarvis en Windows. Responde SOLO con un JSON válido (sin markdown ni <think>). "
        "Acciones permitidas: abrir(objetivo), cerrar(objetivo), ventana(objetivo), "
        "pestana_cerrar(cantidad,navegador), pestana_cerrar_nombre(objetivo,navegador), pestana_nueva(navegador), pestana_reabrir(navegador), "
        "buscar_web(consulta,destino[opera|youtube|chrome|brave|edge]), youtube_canal(canal), youtube_ultimo(tema), "
        "volumen_fijar(nivel), volumen_delta(delta), volumen_mute(estado), "
        "mensajeria_abrir(plataforma), mensajeria_chat(contacto,plataforma), mensajeria_enviar(contacto,plataforma,mensaje,enviar), "
        "mensajeria_chat_actual(plataforma,mensaje,enviar), dictado_escribir(texto), dictado_enviar, dictado_borrar, "
        "responder(texto corto en español <= 2 frases), ignorar. "
        f"Apps/carpetas clave: {apps_disponibles}."
    )

    deadline = time.monotonic() + timeout
    for modelo in modelos:
        restante = deadline - time.monotonic()
        if restante <= 0.25:
            break
        payload = json.dumps(
            {
                "model": modelo,
                "messages": [
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": frase},
                ],
                "temperature": 0.1,
                "max_tokens": max_tokens,
            },
            ensure_ascii=False,
        ).encode("utf-8")
        req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=min(timeout, restante)) as resp:
                raw = resp.read().decode("utf-8", errors="ignore")
            data_resp = json.loads(raw)
            contenido = ((data_resp.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
            validado = _limpiar_respuesta_qwen(contenido)
            if validado is not None:
                return validado
        except urllib.error.HTTPError as e:
            if e.code in (400, 404, 429):
                continue
            return None
        except Exception:
            return None
    return None


def procesar_resultado_vosk(
    resultado: dict,
    cfg: dict,
    ultimas_ejecuciones: dict[str, float] | None = None,
    ahora: float | None = None,
    ejecutor=ejecutar_accion,
    log_path: Path = LOG_PATH,
) -> tuple[str | None, dict | None, str | None]:
    """Procesa un resultado de AcceptWaveform, registra diagnóstico y ejecuta la orden."""
    oido = str(resultado.get("text", "")).strip()
    if not oido:
        return None, None, None

    frase_post, _ = extraer_desde_activacion(
        resultado, cfg["activaciones"], cfg.get("confianza_activacion", 0.25)
    )
    if not frase_post:
        registrar_diagnostico(oido, "ignorado (sin activación)", log_path)
        return None, None, None

    frase_cruda = _extraer_texto_crudo_tras_activacion(oido, frase_post)
    parsed = parsear_comando_jarvis(frase_post, frase_cruda=frase_cruda)
    vino_de_qwen = False
    if not parsed:
        parsed_ia = interpretar_con_qwen(frase_cruda or frase_post, cfg)
        if not parsed_ia or parsed_ia.get("accion") == "ignorar":
            detalle = "ignorado (qwen)" if parsed_ia else f"ignorado (sin verbo de comando: {frase_post})"
            registrar_diagnostico(oido, detalle, log_path)
            return None, None, frase_post
        parsed = parsed_ia
        vino_de_qwen = True

    if ultimas_ejecuciones is not None and ahora is not None:
        clave_cd = f"{parsed['accion']}:{parsed.get('objetivo', '')}:{parsed.get('nivel', parsed.get('delta', parsed.get('estado', '')))}"
        if ahora - ultimas_ejecuciones.get(clave_cd, 0.0) < cfg["cooldown"]:
            registrar_diagnostico(oido, f"ignorado (cooldown {clave_cd})", log_path)
            return None, parsed, frase_post
        ultimas_ejecuciones[clave_cd] = ahora

    respuesta = ejecutor(parsed, cfg)
    if not vino_de_qwen and isinstance(respuesta, str) and respuesta.startswith("No encontré "):
        parsed_ia = interpretar_con_qwen(frase_cruda or frase_post, cfg)
        if parsed_ia and parsed_ia.get("accion") != "ignorar":
            resp_ia = ejecutor(parsed_ia, cfg)
            if resp_ia:
                parsed = parsed_ia
                respuesta = resp_ia

    registrar_diagnostico(oido, respuesta or "sin respuesta", log_path)
    return respuesta, parsed, frase_post


def preparar_respuesta_salida(respuesta: str, cfg: dict, motor_voz: MotorVozNeural | None) -> str:
    """Reproduce con voz neural si está disponible y vacía el texto para evitar doble voz SAPI5."""
    if not respuesta:
        return ""
    if cfg.get("voz_respuesta", True) and motor_voz is not None and motor_voz.activa:
        if motor_voz.hablar(respuesta):
            return ""
    return respuesta


def crear_reconocedor(model: Model) -> KaldiRecognizer:
    recognizer = KaldiRecognizer(model, SAMPLE_RATE)
    recognizer.SetWords(True)
    return recognizer


def main():
    configurar_salida_utf8()
    habilitar_dpi_aware()

    parser = argparse.ArgumentParser(description="Motor local de atajos por voz")
    parser.add_argument("--daemon", action="store_true", help="Modo servicio con eventos JSON")
    args = parser.parse_args()
    daemon = args.daemon

    SetLogLevel(-1)

    try:
        cfg = cargar_config()
    except Exception as e:
        emitir(daemon, {"tipo": "error", "mensaje": f"Error al cargar atajos.json: {e}"}, f"Error: {e}")
        sys.exit(1)

    emitir(daemon, {"tipo": "estado", "estado": "cargando", "mensaje": "Cargando motor de voz local..."}, "Cargando motor de voz local...")
    motor_voz = MotorVozNeural(
        activa=cfg["voz_neural_activa"],
        voz=cfg["voz_neural"],
        velocidad=cfg["voz_neural_velocidad"],
    )
    model_path = asegurar_modelo()
    model = Model(str(model_path))
    recognizer = crear_reconocedor(model)

    audio_queue: queue.Queue[bytes] = queue.Queue(maxsize=200)
    ultimas_ejecuciones: dict[str, float] = {}
    estado_control = {"pausado": False, "detener": False, "recargar": False}
    lock = threading.Lock()

    def vaciar_cola():
        while not audio_queue.empty():
            try:
                audio_queue.get_nowait()
            except queue.Empty:
                break

    if daemon:
        def leer_comandos():
            for linea in sys.stdin:
                cmd = linea.strip().upper()
                if cmd == "PAUSE":
                    with lock:
                        estado_control["pausado"] = True
                    vaciar_cola()
                    emitir(True, {"tipo": "pausa", "pausado": True})
                elif cmd == "RESUME":
                    vaciar_cola()
                    with lock:
                        estado_control["pausado"] = False
                    emitir(True, {"tipo": "pausa", "pausado": False})
                elif cmd == "RELOAD":
                    with lock:
                        estado_control["recargar"] = True
                elif cmd == "QUIT":
                    with lock:
                        estado_control["detener"] = True
                    break

        threading.Thread(target=leer_comandos, daemon=True).start()

    def callback(indata, frames, time_info, status):
        with lock:
            pausado = estado_control["pausado"]
        if pausado:
            return
        try:
            audio_queue.put_nowait(bytes(indata))
        except queue.Full:
            pass

    emitir(
        daemon,
        {
            "tipo": "estado",
            "estado": "listo",
            "atajos": len(cfg["indice"]),
            "voz_respuesta": cfg["voz_respuesta"],
            "sonido_confirmacion": cfg["sonido_confirmacion"],
            "mensaje": "Asistente de voz activo",
        },
        f"Asistente de voz activo ({len(cfg['indice'])} elementos indexados). Presiona Ctrl + C para detener.",
    )
    if cfg["voz_respuesta"] and motor_voz.activa:
        threading.Thread(target=motor_voz.sintetizar_mp3, args=("Asistente listo",), daemon=True).start()

    ultimo_check_config = time.time()
    ultimo_reindex = time.time()

    try:
        with sd.RawInputStream(
            samplerate=SAMPLE_RATE,
            blocksize=8000,
            dtype="int16",
            channels=1,
            callback=callback,
        ):
            while True:
                with lock:
                    if estado_control["detener"]:
                        break
                    recargar = estado_control["recargar"]
                    if recargar:
                        estado_control["recargar"] = False

                ahora = time.time()
                if recargar or (ahora - ultimo_check_config >= 1.5):
                    ultimo_check_config = ahora
                    try:
                        mtime_actual = CONFIG_PATH.stat().st_mtime
                        if recargar or mtime_actual != cfg["mtime"]:
                            cfg = cargar_config()
                            motor_voz.configurar(
                                cfg["voz_neural_activa"],
                                cfg["voz_neural"],
                                cfg["voz_neural_velocidad"],
                            )
                            ultimo_reindex = ahora
                            vaciar_cola()
                            emitir(
                                daemon,
                                {
                                    "tipo": "recargado",
                                    "atajos": len(cfg["indice"]),
                                    "voz_respuesta": cfg["voz_respuesta"],
                                    "sonido_confirmacion": cfg["sonido_confirmacion"],
                                    "mensaje": f"Comandos actualizados ({len(cfg['indice'])} elementos)",
                                },
                                f"Comandos actualizados ({len(cfg['indice'])} elementos).",
                            )
                    except Exception as e:
                        emitir(daemon, {"tipo": "aviso", "mensaje": f"No se pudo recargar atajos.json: {e}"})

                if ahora - ultimo_reindex >= REINDEX_INTERVAL_SEC:
                    ultimo_reindex = ahora
                    try:
                        cfg["indice"] = construir_indice(cfg["entradas_manuales"])
                    except Exception:
                        pass

                try:
                    data = audio_queue.get(timeout=0.4)
                except queue.Empty:
                    continue

                if recognizer.AcceptWaveform(data):
                    resultado = json.loads(recognizer.Result())
                    respuesta, parsed, frase_post = procesar_resultado_vosk(
                        resultado, cfg, ultimas_ejecuciones, ahora
                    )
                    if respuesta and parsed and frase_post:
                        respuesta_emitir = preparar_respuesta_salida(respuesta, cfg, motor_voz)
                        emitir(
                            daemon,
                            {"tipo": "comando", "frase": frase_post, "respuesta": respuesta_emitir, "accion": parsed["accion"]},
                            f"-> {respuesta}",
                        )
    except KeyboardInterrupt:
        emitir(daemon, {"tipo": "estado", "estado": "detenido"}, "Asistente detenido.")
    except Exception as e:
        emitir(daemon, {"tipo": "error", "mensaje": f"Error de micrófono o ejecución: {e}"}, f"Error: {e}")
        sys.exit(1)
    finally:
        motor_voz.detener()


if __name__ == "__main__":
    main()
