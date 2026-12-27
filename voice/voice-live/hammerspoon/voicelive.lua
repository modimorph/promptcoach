local M = {}
local BASE = "http://127.0.0.1:8792"
local function token()
  local f = io.open(os.getenv("HOME") .. "/.config/voice-live/token", "r")
  if not f then return "" end
  local t = f:read("*l") or ""; f:close(); return t
end
local bar = hs.menubar.new()
local colors = { MUTE = { white = 0.6 }, LIVE = { green = 0.75, red = 0.1, blue = 0.3 }, RAW = { red = 0.9, green = 0.2, blue = 0.2 } }
local function show(mode)
  local c = colors[mode] or { white = 0.4 }
  bar:setTitle(hs.styledtext.new("VL " .. (mode or "off"), { color = c, font = { name = ".AppleSystemUIFontBold", size = 13 } }))
end
local function setMode(m)
  hs.http.asyncPost(BASE .. "/mode/" .. m .. "?k=" .. token(), "", nil, function(code, body)
    if code == 200 then show(m); hs.alert.show("voice-live: " .. m, 0.8) else hs.alert.show("voice-live not running", 1) end
  end)
end
local function poll()
  hs.http.asyncGet(BASE .. "/state?k=" .. token(), nil, function(code, body)
    if code == 200 then
      local ok, s = pcall(hs.json.decode, body)
      show(ok and s and s.mode or nil)
    else show(nil) end
  end)
end
M.keys = {
  hs.hotkey.bind({ "ctrl", "alt", "cmd" }, "M", function() setMode("MUTE") end),
  hs.hotkey.bind({ "ctrl", "alt", "cmd" }, "R", function() setMode("RAW") end),
  hs.hotkey.bind({ "ctrl", "alt", "cmd" }, "L", function() setMode("LIVE") end),
}
M.timer = hs.timer.doEvery(0.5, poll)
show(nil)
return M
