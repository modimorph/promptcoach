
local hud = {}

local W, H = 260, 58
local FPS = 1 / 40
local WAVES = {
  { color = { red = 0.20, green = 0.85, blue = 1.00 }, freq = 1.6, speed = 0.21, amp = 1.00 },
  { color = { red = 0.95, green = 0.30, blue = 0.85 }, freq = 2.3, speed = -0.16, amp = 0.80 },
  { color = { red = 0.55, green = 0.45, blue = 1.00 }, freq = 3.1, speed = 0.27, amp = 0.60 },
}
local WAVE_X0, WAVE_X1 = 48, W - 62
local POINTS = 48

local c, timer = nil, nil
local mode, phase, level, target, started, fadeAt = "hidden", 0, 0, 0, 0, nil

local function frame()
  local scr = hs.screen.mainScreen():frame()
  return { x = scr.x + (scr.w - W) / 2, y = scr.y + scr.h - H - 70, w = W, h = H }
end

local function waveCoords(i, t)
  local wv = WAVES[i]
  local pts, mid, span = {}, H / 2, WAVE_X1 - WAVE_X0
  local a = (4 + 20 * level) * wv.amp
  for p = 0, POINTS do
    local u = p / POINTS
    local env = (1 - (2 * u - 1) ^ 2) ^ 2
    local y = mid + a * env * math.sin(u * wv.freq * 2 * math.pi + t * wv.speed * 30)
    pts[#pts + 1] = { x = WAVE_X0 + u * span, y = y }
  end
  return pts
end

local function build()
  c = hs.canvas.new(frame())
  c:level(hs.canvas.windowLevels.overlay)
  c:behavior({ "canJoinAllSpaces", "stationary", "ignoresCycle" })
  c:clickActivating(false)
  c[1] = { type = "rectangle", action = "fill", roundedRectRadii = { xRadius = H / 2, yRadius = H / 2 },
           fillColor = { white = 0.06, alpha = 0.92 },
           withShadow = true, shadow = { blurRadius = 18, color = { white = 0, alpha = 0.55 }, offset = { h = -4, w = 0 } } }
  c[2] = { type = "rectangle", action = "stroke", roundedRectRadii = { xRadius = H / 2, yRadius = H / 2 },
           strokeColor = { white = 1, alpha = 0.10 }, strokeWidth = 1 }
  c[3] = { type = "circle", action = "fill", center = { x = 26, y = H / 2 }, radius = 11,
           fillGradient = "radial", fillGradientColors = { { red = 1, green = 0.3, blue = 0.4, alpha = 1 }, { red = 1, green = 0.2, blue = 0.5, alpha = 0 } } }
  c[4] = { type = "circle", action = "fill", center = { x = 26, y = H / 2 }, radius = 5,
           fillColor = { red = 1, green = 0.27, blue = 0.35 } }
  for i = 1, #WAVES do
    c[4 + i] = { type = "segments", action = "stroke", closed = false,
                 strokeColor = { red = WAVES[i].color.red, green = WAVES[i].color.green, blue = WAVES[i].color.blue, alpha = 0.9 },
                 strokeWidth = 2.2, coordinates = waveCoords(i, 0) }
  end
  c[8] = { type = "text", text = "", frame = { x = W - 60, y = H / 2 - 9, w = 50, h = 20 },
           textFont = ".AppleSystemUIFontMonospaced-Medium", textSize = 13,
           textColor = { white = 1, alpha = 0.75 }, textAlignment = "right" }
  c[9] = { type = "text", text = "", frame = { x = 44, y = H / 2 - 10, w = W - 60, h = 22 },
           textFont = ".AppleSystemUIFont", textSize = 14, textColor = { white = 1, alpha = 0.9 },
           textAlignment = "center" }
end

local function setWavesAlpha(a)
  for i = 1, #WAVES do
    local col = c[4 + i].strokeColor
    c[4 + i].strokeColor = { red = col.red, green = col.green, blue = col.blue, alpha = a }
  end
end

local function tick()
  if not c then return end
  local now = hs.timer.secondsSinceEpoch()
  phase = phase + FPS
  if mode == "listening" then
    level = level + (target - level) * 0.25
    for i = 1, #WAVES do c[4 + i].coordinates = waveCoords(i, phase) end
    local pulse = 9 + 4 * level + 1.5 * math.sin(phase * 6)
    c[3].radius = pulse + 4
    local s = math.floor(now - started)
    c[8].text = string.format("%d:%02d", s // 60, s % 60)
  elseif mode == "transcribing" then
    local a = 0.55 + 0.4 * (0.5 + 0.5 * math.sin(phase * 5))
    c[9].textColor = { white = 1, alpha = a }
    c[3].radius = 10 + 3 * math.sin(phase * 4)
  end
  if fadeAt and now >= fadeAt then
    local k = math.max(0, 1 - (now - fadeAt) / 0.35)
    c:alpha(k)
    if k == 0 then hud.hide() end
  end
end

local function show()
  if not c then build() end
  c:frame(frame())
  c:alpha(1)
  fadeAt = nil
  c:show()
  if not timer then timer = hs.timer.doEvery(FPS, tick) end
end

function hud.listening()
  show()
  mode, started, level, target = "listening", hs.timer.secondsSinceEpoch(), 0, 0
  c[4].fillColor = { red = 1, green = 0.27, blue = 0.35 }
  c[3].fillGradientColors = { { red = 1, green = 0.3, blue = 0.4, alpha = 1 }, { red = 1, green = 0.2, blue = 0.5, alpha = 0 } }
  setWavesAlpha(0.9)
  c[9].text = ""
  c[9].textColor = { white = 1, alpha = 0.9 }
end

function hud.starting()
  show()
  mode, started, level, target = "starting", hs.timer.secondsSinceEpoch(), 0, 0
  setWavesAlpha(0)
  c[8].text = ""
  c[9].text = "Mic starting…"
  c[9].textColor = { white = 1, alpha = 0.6 }
  c[4].fillColor = { white = 0.55, alpha = 1 }
  c[3].fillGradientColors = { { white = 0.6, alpha = 0.6 }, { white = 0.6, alpha = 0 } }
  c[3].radius = 10
end

function hud.level(db)
  local v = (db + 60) / 42
  target = math.max(0, math.min(1, v))
end

function hud.transcribing()
  show()
  mode = "transcribing"
  setWavesAlpha(0)
  c[8].text = ""
  c[9].text = "Transcribing…"
  c[4].fillColor = { red = 0.6, green = 0.45, blue = 1 }
  c[3].fillGradientColors = { { red = 0.6, green = 0.45, blue = 1, alpha = 1 }, { red = 0.5, green = 0.3, blue = 1, alpha = 0 } }
end

local function finish(text, rgb, hold)
  show()
  mode = "done"
  setWavesAlpha(0)
  c[8].text = ""
  c[9].text = text
  c[9].textColor = { white = 1, alpha = 0.95 }
  c[4].fillColor = rgb
  c[3].fillGradientColors = { { red = rgb.red, green = rgb.green, blue = rgb.blue, alpha = 0.9 }, { red = rgb.red, green = rgb.green, blue = rgb.blue, alpha = 0 } }
  c[3].radius = 12
  fadeAt = hs.timer.secondsSinceEpoch() + hold
end

function hud.done(msg) finish(msg or "✓ Pasted", { red = 0.25, green = 0.85, blue = 0.45 }, 0.9) end
function hud.fail(msg) finish(msg or "✗ Failed", { red = 1, green = 0.35, blue = 0.3 }, 2.2) end
function hud.cancelled() finish("Cancelled", { white = 0.6, red = 0.6, green = 0.6, blue = 0.6 }, 0.6) end

function hud.hide()
  mode = "hidden"
  fadeAt = nil
  if timer then timer:stop(); timer = nil end
  if c then c:hide() end
end

return hud
