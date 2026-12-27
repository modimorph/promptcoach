require("hs.ipc")
hud = require("dictation_hud")

local USE_MAC_STT = false
local STT_URL    = USE_MAC_STT and "http://127.0.0.1:8790/v1/audio/transcriptions" or "http://100.100.0.10:8790/v1/audio/transcriptions"
local STT_MODEL  = "mlx-community/Qwen3-ASR-1.7B-8bit"
local FFMPEG     = "/opt/homebrew/bin/ffmpeg"
local CURL       = "/usr/bin/curl"
local TMP        = os.getenv("TMPDIR")
local WAV        = TMP .. "hs-dictation.wav"
local LEVELS     = TMP .. "hs-dictation-level.txt"
local SILENCE    = TMP .. "hs-silence.wav"
local DOUBLE_TAP = 0.50
local TAP_MAX    = 0.25
local MAX_SECONDS = 300
local KEEPWARM   = 240

local state = "idle"
recTask = nil
local recStartedAt, autoStop, armTimer, levelTimer = 0, nil, nil, nil
local shiftDownAt, otherKey, lastTapAt = nil, false, 0
local discard = false
local live = false

dictationMenu = hs.menubar.new()
local function setState(s)
  print(string.format("dict: %s -> %s", state, s))
  state = s
  if dictationMenu then
    dictationMenu:setTitle(s == "recording" and "🔴" or (s == "transcribing" and "⏳" or "🎙"))
  end
end
setState("idle")

if not hs.fs.attributes(SILENCE) then
  hs.execute(FFMPEG .. " -loglevel error -f lavfi -i anullsrc=r=16000:cl=mono -t 0.5 -y '" .. SILENCE .. "'")
end
local function warm()
  if warmTask and warmTask:isRunning() then return end
  warmTask = hs.task.new(CURL, nil, { "-s", "-m", "60", "-o", "/dev/null", "-X", "POST", "-H", "X-VL-Src: eval", STT_URL,
    "-F", "file=@" .. SILENCE, "-F", "model=" .. STT_MODEL })
  warmTask:start()
end
warm()

local function paste(text)
  local saved = hs.pasteboard.getContents()
  hs.pasteboard.setContents(text)
  hs.eventtap.keyStroke({ "cmd" }, "v", 0)
  restoreTimer = hs.timer.doAfter(0.6, function() if saved then hs.pasteboard.setContents(saved) end end)
end

local function transcribe()
  hs.execute("cp '" .. WAV .. "' '" .. TMP .. "hs-dictation-last.wav'")
  setState("transcribing")
  hud.transcribing()
  local t0 = hs.timer.secondsSinceEpoch()
  sttTask = hs.task.new(CURL, function(code, out, err)
    sttTask = nil
    setState("idle")
    local ok, d = pcall(hs.json.decode, out or "")
    local text = (ok and d and type(d.text) == "string") and d.text:gsub("^%s+", ""):gsub("%s+$", "") or nil
    print(string.format("stt: code=%s %.2fs chars=%s", tostring(code),
      hs.timer.secondsSinceEpoch() - t0, text and #text or -1))
    if text and #text > 0 then
      paste(text)
      hud.done()
    elseif ok and d and d.text == "" then
      hud.fail("No speech heard")
    else
      hud.fail("✗ STT server not answering")
      print("stt error: " .. tostring(err) .. " " .. tostring(out))
    end
  end, { "-s", "-m", "120", "-X", "POST", STT_URL, "-F", "file=@" .. WAV, "-F", "model=" .. STT_MODEL, "-F", "language=English" })
  sttTask:start()
end

local function readLevel()
  local f = io.open(LEVELS, "r")
  if not f then return end
  local size = f:seek("end")
  if size and size > 0 then
    f:seek("set", math.max(0, size - 120))
    local tail = f:read("*a") or ""
    local db
    for v in tail:gmatch("RMS_level=(%-?[%d%.inf]+)") do db = v end
    db = tonumber(db)
    if db then
      if not live and state == "recording" then live = true; hud.listening() end
      live = true
      hud.level(db)
    end
  end
  f:close()
end

local function stopTimers()
  if autoStop then autoStop:stop(); autoStop = nil end
  if armTimer then armTimer:stop(); armTimer = nil end
  if levelTimer then levelTimer:stop(); levelTimer = nil end
end

local function arm()
  os.remove(WAV); os.remove(LEVELS)
  discard, live = false, false
  local dev = hs.audiodevice.defaultInputDevice()
  local name = dev and dev:name() or "MacBook Pro Microphone"
  recTask = hs.task.new(FFMPEG, function()
    recTask = nil
    stopTimers()
    if discard then
      if state ~= "idle" then setState("idle") end
      return
    end
    local attr = hs.fs.attributes(WAV)
    if not attr or attr.size < 8000 then setState("idle"); hud.fail("No audio recorded"); return end
    transcribe()
  end, { "-hide_banner", "-loglevel", "error", "-thread_queue_size", "1024",
         "-f", "avfoundation", "-i", ":" .. name, "-ac", "1", "-ar", "16000",
         "-af", "asetnsamples=n=800:p=0,astats=metadata=1:reset=1,ametadata=mode=print:key=lavfi.astats.Overall.RMS_level:file=" .. LEVELS,
         "-y", WAV })
  recTask:start()
  setState("armed")
  warm()
  armTimer = hs.timer.doAfter(DOUBLE_TAP + 0.05, function()
    armTimer = nil
    if state == "armed" then discard = true; setState("idle"); if recTask then recTask:terminate() end end
  end)
end

local function beginRecording()
  if armTimer then armTimer:stop(); armTimer = nil end
  setState("recording")
  recStartedAt = hs.timer.secondsSinceEpoch()
  hud.starting()
  levelTimer = hs.timer.doEvery(0.05, readLevel)
  autoStop = hs.timer.doAfter(MAX_SECONDS, function() if recTask then recTask:interrupt() end end)
end

local function stopRecording(cancel)
  discard = cancel or false
  if cancel then setState("idle"); hud.cancelled() end
  if recTask then recTask:interrupt() end
end

local function onShiftTap()
  local now = hs.timer.secondsSinceEpoch()
  print(string.format("dict: tap state=%s since=%.2f", state, now - lastTapAt))
  if state == "recording" then stopRecording(false); lastTapAt = 0; return end
  if state == "transcribing" then return end
  if state == "armed" and (now - lastTapAt) <= DOUBLE_TAP then
    lastTapAt = 0
    beginRecording()
    return
  end
  if state == "idle" then
    lastTapAt = now
    arm()
  end
end

dictTestTap = function() onShiftTap() end

local T = hs.eventtap.event.types
dictationWatcher = hs.eventtap.new({ T.flagsChanged, T.keyDown }, function(e)
  if e:getType() == T.keyDown then
    if shiftDownAt then otherKey = true end
    if state == "recording" and e:getKeyCode() == hs.keycodes.map.escape then
      stopRecording(true); return true
    end
    if state == "armed" then
      discard = true; setState("idle")
      if armTimer then armTimer:stop(); armTimer = nil end
      if recTask then recTask:terminate() end
    end
    return false
  end
  local f = e:getFlags()
  local onlyShift = f.shift and not (f.cmd or f.alt or f.ctrl or f.fn)
  if onlyShift and not shiftDownAt then
    shiftDownAt = hs.timer.secondsSinceEpoch(); otherKey = false
  elseif not f.shift and shiftDownAt then
    local held = hs.timer.secondsSinceEpoch() - shiftDownAt
    shiftDownAt = nil
    if not otherKey and held <= TAP_MAX then onShiftTap() end
  elseif f.shift and (f.cmd or f.alt or f.ctrl) then
    otherKey = true
  end
  return false
end)
dictationWatcher:start()

watcherKeeper = hs.timer.doEvery(5, function()
  if not dictationWatcher:isEnabled() then dictationWatcher:start() end
end)

hs.alert.show("Dictation anywhere: double-tap Shift", 1)
hs.autoLaunch(true)
