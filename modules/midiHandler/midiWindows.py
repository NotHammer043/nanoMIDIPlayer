import bisect
import keyboard
import mido
import os
import threading
import time
import random

from pynput import keyboard as pynputKeyboard
from modules.functions import mainFunctions
from modules import configuration

SHIFT_SYMBOLS = frozenset("!@$%^*(")
BLOCKED_KEYS = frozenset({f"f{i}" for i in range(1, 13)} | {"tab", "backspace", "esc"})

stateLock = threading.RLock()
pressedKeys = set()
heldKeys = set()
activeTransposedNotes = {}
noteToKeyMap = {}  # Maps MIDI note -> set of keyboard keys it owns

_velocityCacheKey = None
_velocityThresholds = []
_velocityValues = []

_pynputController = None

log = mainFunctions.log

def _getPynputController():
    global _pynputController
    if _pynputController is None:
        _pynputController = pynputKeyboard.Controller()
    return _pynputController

def logKeys(action, key):
    if isinstance(key, pynputKeyboard.Key):
        keyName = key.name if key.name else str(key)
    else:
        keyName = str(key)
    with stateLock:
        if action == "press":
            pressedKeys.add(keyName)
        elif action == "release":
            pressedKeys.discard(keyName)
        if pressedKeys:
            msg = f"{action}: {'+'.join(sorted(pressedKeys))}"
        else:
            msg = f"{action}: {keyName}"
    log(msg)

specialKeyMap = {
    "shift": pynputKeyboard.Key.shift,
    "ctrl": pynputKeyboard.Key.ctrl,
    "alt": pynputKeyboard.Key.alt,
    "space": pynputKeyboard.Key.space
}

def translateKey(key):
    keyLower = key.lower() if isinstance(key, str) else key
    if isinstance(keyLower, str) and keyLower in specialKeyMap:
        return specialKeyMap[keyLower]
    elif isinstance(keyLower, str) and len(keyLower) == 1:
        return keyLower
    elif isinstance(key, pynputKeyboard.Key):
        return key
    else:
        raise ValueError(f"Unsupported key for pynput: {key}")

def isBlockedKey(keyObj):
    if isinstance(keyObj, str):
        return keyObj.lower() in BLOCKED_KEYS
    if isinstance(keyObj, pynputKeyboard.Key):
        name = getattr(keyObj, "name", None)
        if isinstance(name, str) and name.lower() in BLOCKED_KEYS:
            return True
        s = str(keyObj).lower()
        if s.startswith("key.f") and any(s.startswith(f"key.f{i}") for i in range(1, 13)):
            return True
        return False
    return False

def press(key):
    inputModule = configuration.configData["midiPlayer"]["inputModule"]
    if inputModule == "pynput":
        keyObj = translateKey(key)
        if isBlockedKey(keyObj):
            return
        _getPynputController().press(keyObj)
        with stateLock:
            heldKeys.add(keyObj)
        logKeys("press", keyObj)
    else:
        keyboard.press(key)
        with stateLock:
            heldKeys.add(key)
        logKeys("press", key)

def release(key):
    inputModule = configuration.configData["midiPlayer"]["inputModule"]
    if inputModule == "pynput":
        keyObj = translateKey(key)
        if isBlockedKey(keyObj):
            return
        _getPynputController().release(keyObj)
        with stateLock:
            heldKeys.discard(keyObj)
        logKeys("release", keyObj)
    else:
        keyboard.release(key)
        with stateLock:
            heldKeys.discard(key)
        logKeys("release", key)

stopEvent = threading.Event()
clockThreadRef = None
keyboardHandlers = []
timerList = set()

closeThread = False
paused = False
playThread = None
playbackSpeed = 1.0
sustainActive = False
heldNoteCount = 0

def getPianoFingerLimit():
    return int(configuration.configData.get("midiPlayer", {}).get("fingerLimit", 11))

def findVelocityKey(velocity):
    global _velocityCacheKey, _velocityThresholds, _velocityValues
    velocityMap = configuration.configData["midiPlayer"]["pianoMap"]["velocityMap"]
    cacheKey = tuple(velocityMap.items())
    if cacheKey != _velocityCacheKey:
        pairs = sorted((int(k), v) for k, v in velocityMap.items())
        _velocityThresholds = [p[0] for p in pairs]
        _velocityValues = [p[1] for p in pairs]
        _velocityCacheKey = cacheKey

    if not _velocityThresholds:
        return "1"

    idx = bisect.bisect_left(_velocityThresholds, velocity)
    if idx == 0:
        return _velocityValues[0]
    if idx >= len(_velocityThresholds):
        return _velocityValues[-1]
    before = _velocityThresholds[idx - 1]
    after = _velocityThresholds[idx]
    if (after - velocity) < (velocity - before):
        return _velocityValues[idx]
    return _velocityValues[idx - 1]

def pressAndMaybeRelease(key):
    global heldNoteCount
    limit = getPianoFingerLimit()
    with stateLock:
        if limit <= 10 and heldNoteCount >= limit:
            log(f"Finger limit ({limit}) reached, skipping note")
            return
        heldNoteCount += 1

    press(key)
    customHold = configuration.configData["midiPlayer"]["customHoldLength"]
    if customHold["enabled"]:
        t = None
        def _timerRelease():
            global heldNoteCount
            release(key)
            with stateLock:
                heldNoteCount = max(0, heldNoteCount - 1)
                if t is not None:
                    timerList.discard(t)
        t = threading.Timer(customHold["noteLength"], _timerRelease)
        with stateLock:
            timerList.add(t)
        t.start()

def simulateKey(msgType, note, velocity):
    global heldNoteCount
    midiCfg = configuration.configData["midiPlayer"]
    note = note + midiCfg.get("pitchOffset", 0) + midiCfg.get("transposeOffset", 0)
    allow88 = midiCfg["88Keys"]

    pianoMap = midiCfg["pianoMap"]
    letterNoteMap = pianoMap["61keyMap"]
    noteStr = str(note)

    key = letterNoteMap.get(noteStr)
    if key is None and allow88:
        map88 = pianoMap["88keyMap"]
        key = map88["lowNotes"].get(noteStr) or map88["highNotes"].get(noteStr)

    if key is None:
        log(f"out of range: {note}")
        return

    if msgType == "note_on":
        if midiCfg["velocity"]:
            velocityKey = findVelocityKey(velocity)
            press("alt")
            press(velocityKey)
            release(velocityKey)
            release("alt")

        if 36 <= note <= 96:
            isShiftSymbol = key in SHIFT_SYMBOLS
            if midiCfg["noDoubles"]:
                baseKey = letterNoteMap[str(note - 1)] if isShiftSymbol else key.lower()
                toRelease = []
                with stateLock:
                    for otherNote, keys in list(noteToKeyMap.items()):
                        if baseKey in keys:
                            keys.discard(baseKey)
                            toRelease.append(baseKey)
                            if not keys:
                                del noteToKeyMap[otherNote]
                            break
                for k in toRelease:
                    release(k)

            notePressedKeys = set()
            if isShiftSymbol:
                baseKey = letterNoteMap[str(note - 1)]
                press("shift")
                pressAndMaybeRelease(baseKey)
                release("shift")
                notePressedKeys.add(baseKey)
            elif key.isupper():
                lowerKey = key.lower()
                press("shift")
                pressAndMaybeRelease(lowerKey)
                release("shift")
                notePressedKeys.add(lowerKey)
            else:
                pressAndMaybeRelease(key)
                notePressedKeys.add(key)

            if notePressedKeys:
                with stateLock:
                    noteToKeyMap[note] = notePressedKeys
        else:
            lowerKey = key.lower()
            release(lowerKey)
            press("ctrl")
            pressAndMaybeRelease(lowerKey)
            release("ctrl")

    elif msgType == "note_off":
        if 36 <= note <= 96:
            with stateLock:
                owned = noteToKeyMap.pop(note, None)
            if owned:
                for k in owned:
                    release(k)
        else:
            release(key.lower())
        with stateLock:
            heldNoteCount = max(0, heldNoteCount - 1)

def parseMidi(message):
    global sustainActive
    if message.type == "control_change" and configuration.configData["midiPlayer"]["sustain"]:
        if not sustainActive and message.value > configuration.configData["midiPlayer"]["sustainCutoff"]:
            sustainActive = True
            press("space")
        elif sustainActive and message.value < configuration.configData["midiPlayer"]["sustainCutoff"]:
            sustainActive = False
            release("space")
    elif message.type in ("note_on", "note_off"):
        try:
            if message.velocity == 0:
                simulateKey("note_off", message.note, message.velocity)
            else:
                simulateKey(message.type, message.note, message.velocity)
        except IndexError:
            pass
    return sustainActive

def playMidiOnce(midiFile):
    global sustainActive, paused
    mid = mido.MidiFile(midiFile, clip=True)
    startTime = time.monotonic()
    currentTime = 0
    wasPaused = False
    
    for msg in mid:
        if stopEvent.is_set() or closeThread:
            return False
        
        adjustedDelay = msg.time / playbackSpeed
        if configuration.configData["midiPlayer"]["randomFail"]["enabled"] and not msg.is_meta:
            if random.random() < configuration.configData["midiPlayer"]["randomFail"]["speed"] / 100:
                speedFactor = random.uniform(0.5, 1.5)
                adjustedDelay *= speedFactor
        
        currentTime += adjustedDelay
        targetTime = startTime + currentTime
        
        while time.monotonic() < targetTime:
            if stopEvent.is_set() or closeThread:
                return False
            
            if paused and not wasPaused:
                wasPaused = True
                if configuration.configData["midiPlayer"]["releaseOnPause"]:
                    for key in list(heldKeys):
                        release(key)
                    if sustainActive:
                        release("space")
                        sustainActive = False
            
            if not paused and wasPaused:
                wasPaused = False

            while paused and not (stopEvent.is_set() or closeThread):
                pauseStart = time.monotonic()
                time.sleep(0.05)
                pauseDuration = time.monotonic() - pauseStart
                startTime += pauseDuration
                targetTime += pauseDuration
            
            remaining = targetTime - time.monotonic()
            if remaining > 0:
                sleepChunk = min(remaining, 0.005)
                time.sleep(sleepChunk)
                
        if msg.is_meta:
            continue
        
        if paused:
            if msg.type == "control_change" and msg.control == 64:
                if not configuration.configData["midiPlayer"]["sustain"]:
                    continue
                if msg.value > configuration.configData["midiPlayer"]["sustainCutoff"]:
                    sustainActive = True
                else:
                    sustainActive = False
            continue
        
        if hasattr(msg, "note"):
            if msg.type == "note_on" and msg.velocity > 0:
                if configuration.configData["midiPlayer"]["randomFail"]["enabled"] and random.random() < configuration.configData["midiPlayer"]["randomFail"]["transpose"] / 100:
                    delta = random.randint(-12, 12)
                    newNote = msg.note + delta
                    if msg.note not in activeTransposedNotes:
                        activeTransposedNotes[msg.note] = []
                    activeTransposedNotes[msg.note].append(newNote)
                    original = msg.note
                    msg.note = newNote
                    parseMidi(msg)
                    msg.note = original
                    continue
            if msg.type == "note_off" or (msg.type == "note_on" and msg.velocity == 0):
                if msg.note in activeTransposedNotes and activeTransposedNotes[msg.note]:
                    transNote = activeTransposedNotes[msg.note].pop(0)
                    if not activeTransposedNotes[msg.note]:
                        del activeTransposedNotes[msg.note]
                    original = msg.note
                    msg.note = transNote
                    parseMidi(msg)
                    msg.note = original
                    continue
        parseMidi(msg)
    
    return True

def playMidiFile(midiFile):
    log("nanoMIDI Mid2VK Translator v3.0")
    log(f"Playing MIDI file: {midiFile}")
    while not (stopEvent.is_set() or closeThread):
        finished = playMidiOnce(midiFile)
        if not configuration.configData["midiPlayer"]["loopSong"] or not finished or stopEvent.is_set() or closeThread:
            break
        for key in list(heldKeys):
            release(key)

    if not configuration.configData["midiPlayer"]["loopSong"]:
        from modules.functions.midiPlayerFunctions import stopPlayback
        stopPlayback()

def formatTime(seconds):
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    return f"{hours:0}:{minutes:02}:{secs:02}"

def clockThread(totalSeconds, updateCallback=None):
    global closeThread, playbackSpeed, paused
    currentSeconds = 0
    while not (stopEvent.is_set() or closeThread):
        if not paused:
            shown = currentSeconds % max(1, int(totalSeconds))
            formattedTime = f"{formatTime(shown)} / {formatTime(totalSeconds)}"
            if configuration.configData['appUI']['timestamp']:
                if updateCallback:
                    updateCallback(formattedTime)
                else:
                    log(formattedTime)
            currentSeconds += 1
            for _ in range(10):
                if stopEvent.is_set() or closeThread:
                    break
                time.sleep(0.1 / playbackSpeed)
        else:
            time.sleep(0.1)


def startPlayback(midiFile, updateCallback=None):
    global playThread, stopEvent, clockThreadRef, closeThread, paused
    stopEvent.clear()
    closeThread = False
    paused = False
    if playThread is not None and isinstance(playThread, threading.Thread) and playThread.is_alive():
        return
    totalSeconds = mido.MidiFile(midiFile, clip=True).length
    playThread = threading.Thread(target=playMidiFile, args=(midiFile,), daemon=True)
    clockThreadRef = threading.Thread(target=clockThread, args=(totalSeconds, updateCallback), daemon=True)
    clockThreadRef.start()
    playThread.start()

def pausePlayback():
    global paused, sustainActive
    paused = not paused
    
    if paused:
        if configuration.configData["midiPlayer"]["releaseOnPause"]:
            for key in list(heldKeys):
                release(key)
            if sustainActive:
                release("space")
                sustainActive = False
    
    log("Playback paused." if paused else "Playback resumed.")

def changeSpeed(amount):
    global playbackSpeed
    playbackSpeed = max(0.1, min(5.0, playbackSpeed + amount))
    log(f"Speed: {playbackSpeed * 100:.0f}%")

def stopPlayback():
    global closeThread, stopEvent, playThread, clockThreadRef, keyboardHandlers, timerList, heldNoteCount
    if closeThread or stopEvent.is_set():
        return
    
    stopEvent.set()
    closeThread = True
    with stateLock:
        heldNoteCount = 0
        keysToRelease = list(heldKeys)
        timersToCancel = list(timerList)
        timerList.clear()
        noteToKeyMap.clear()
        pressedKeys.clear()
    for key in keysToRelease:
        try:
            release(key)
        except Exception:
            pass
    for t in timersToCancel:
        try:
            t.cancel()
        except Exception:
            pass
    try:
        for h in list(keyboardHandlers):
            try:
                keyboard.unhook(h)
            except Exception:
                pass
        keyboardHandlers.clear()
    except Exception:
        pass
    if playThread is not None and isinstance(playThread, threading.Thread):
        try:
            playThread.join(timeout=1.0)
        except Exception:
            pass
    if clockThreadRef is not None and isinstance(clockThreadRef, threading.Thread):
        try:
            clockThreadRef.join(timeout=1.0)
        except Exception:
            pass
    log("Playback fully stopped.")