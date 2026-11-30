-- Svědci Herčíka – Kronika
-- Zapisuje průběh výpravy do SvedciKronikaDB (SavedVariables). Soubor se zapíše při logoutu
-- nebo /reload, pak ho přečte runlog.py v repu a udělá z něj runs/*.json pro kroniku.
--
-- Forever klient (jako Midnight) addonům nedá combat log: COMBAT_LOG_EVENT_UNFILTERED je
-- chráněný a jeho registrace hodí okno „addon zablokoval akci“. Screenshot() je chráněný taky.
-- Proto se tu bere jen to, co je veřejné: bossové (ENCOUNTER_*), loot chat, smrti a oživení
-- z pollování party, souboje z vlastního combat stavu a level upy. Příčiny smrtí, pully a CC
-- čte runlog.py ze souboru WoWCombatLog (/combatlog), který zapisuje sám klient.

local ADDON = ...
local KEEP_RUNS = 40          -- kolik výprav držet v SavedVariables
local REJOIN = 2 * 3600       -- návrat do stejné instance do 2 h = pořád stejná výprava

SvedciKronikaBosses = SvedciKronikaBosses or {}

local f = CreateFrame("Frame")
local run                     -- aktuální výprava (tabulka v DB) nebo nil
local dead = {}               -- jméno -> čas smrti (čekáme na oživení)
local ghost = {}              -- jméno -> true, když po smrti releasnul (pak „alive“ = běh od hřbitova)
local fighting = false
local bossDone = {}

local function now() return time() end
local function rel() return run and (now() - run.start) or 0 end

-- hodnota, kterou klient v boji tají (secret value), se nedá porovnat; bereme ji jako neznámou
local secret = rawget(_G, "issecretvalue")
local function plain(v)
  if secret and secret(v) then return nil end
  return v
end

local function units()
  local list = { "player" }
  if IsInRaid() then
    for i = 1, GetNumGroupMembers() do list[#list + 1] = "raid" .. i end
  else
    for i = 1, GetNumSubgroupMembers() do list[#list + 1] = "party" .. i end
  end
  return list
end

local function fullName(unit)
  local name, realm = UnitName(unit)
  name, realm = plain(name), plain(realm)
  if not name then return nil end
  if realm and realm ~= "" then name = name .. "-" .. realm end
  return name
end

local function log(kind, data)
  if not run then return end
  data = data or {}
  data.e = kind
  data.t = rel()
  run.events[#run.events + 1] = data
end

local function rememberRoster()
  if not run then return end
  for _, u in ipairs(units()) do
    local name = fullName(u)
    if name and not run.party[name] then
      local _, cls = UnitClass(u)
      run.party[name] = { class = plain(cls), level = plain(UnitLevel(u)) }
    end
  end
end

-- ---------- zápis combat logu do souboru ----------
-- LoggingCombat(true) zapne totéž co /combatlog: klient sám píše Logs/WoWCombatLog*.txt.
-- Jestli to Forever addonu dovolí, se ověří jednou ručně (/svedci log); teprve po úspěchu
-- (autolog) se zapíná samo při vstupu do instance, ať okno o zablokované akci neskáče pořád.

local function combatLogOn()
  return type(LoggingCombat) == "function" and plain(LoggingCombat()) == true
end

local function startCombatLog()
  if type(LoggingCombat) ~= "function" then return false end
  if combatLogOn() then return true end
  pcall(LoggingCombat, true)
  return combatLogOn()
end

-- ---------- začátek a konec výpravy ----------

local function startRun(zone, manual)
  local db = SvedciKronikaDB
  local last = db.runs[#db.runs]
  if last and last.zone == zone and last.stop and now() - last.stop < REJOIN then
    run = last                      -- doběhli jsme od hřbitova nebo se vrátili po přestávce
    run.stop = nil
    log("enter")
  else
    run = { zone = zone, start = now(), me = fullName("player"), party = {}, events = {}, mobs = {},
      addon = (C_AddOns and C_AddOns.GetAddOnMetadata or GetAddOnMetadata)(ADDON, "Version") }
    run.manual = manual or nil
    db.runs[#db.runs + 1] = run
    while #db.runs > KEEP_RUNS do table.remove(db.runs, 1) end
    bossDone = {}
    print("|cff88ccffKronika:|r zapisuju " .. zone)
  end
  rememberRoster()
  if SvedciKronikaDB.autolog then          -- bez ověření LoggingCombat nevoláme vůbec, ani na čtení
    run.combatlog = startCombatLog() or nil
  end
  if not run.combatlog then
    print("|cff88ccffKronika:|r pro příčiny smrtí zapni |cffffff00/combatlog|r")
  end
end

local function stopRun()
  if not run then return end
  log("leave")
  run.stop = now()
  run.away = nil
  run = nil
  fighting = false
end

-- Mrtvý zapisovatel běží od hřbitova mimo instanci: zápis běží dál, ať se neztratí smrti ostatních
-- (v Dalaranu tak zmizely tři). Skončí, až se vrátí, nebo když je venku zase živý.
local function deadOrGhost(u) return plain(UnitIsDeadOrGhost(u)) == true end

local function checkZone()
  local isIn, kind = IsInInstance()
  local zone = GetInstanceInfo()
  if isIn and (kind == "party" or kind == "raid") then
    if run and run.away and run.zone == zone then
      run.away = nil
      log("back")
    elseif not run or run.zone ~= zone then
      if run then stopRun() end
      startRun(zone)
    end
  elseif run and not run.manual then
    if deadOrGhost("player") then
      if not run.away then
        run.away = true
        log("away")
      end
    else
      stopRun()
    end
  end
end

-- ---------- bossové ----------

local function bossKill(name, how)
  if not run or not name or bossDone[name] then return end
  bossDone[name] = true
  log("boss", { name = name, how = how })
end

-- ---------- smrti a oživení (polling party) ----------

-- bojuje někdo z party? Vlastní combat stav nestačí: mrtvý zapisovatel z boje vypadne hned.
-- koho jsme pullnuli: healer má v targetu většinou hráče, takže první nepřátelský target v partě,
-- tank (podle role) napřed
local function pullTarget()
  local list = { "target" }
  local tanks, rest = {}, {}
  for _, u in ipairs(units()) do
    if u ~= "player" then
      local role = UnitGroupRolesAssigned and plain(UnitGroupRolesAssigned(u))
      table.insert(role == "TANK" and tanks or rest, u .. "target")
    end
  end
  for _, t in ipairs(tanks) do list[#list + 1] = t end
  for _, t in ipairs(rest) do list[#list + 1] = t end
  for _, t in ipairs(list) do
    if plain(UnitExists(t)) and plain(UnitCanAttack("player", t)) and not plain(UnitIsPlayer(t)) then
      return plain(UnitName(t))
    end
  end
end

local function anyCombat()
  if fighting then return true end
  for _, u in ipairs(units()) do
    if plain(UnitAffectingCombat(u)) then return true end
  end
  return false
end

local function tick()
  if not run then return end
  if run.away and not deadOrGhost("player") then
    stopRun()                     -- venku oživen (spirit healer), dál už jde o něco jiného
    return
  end
  local inCombat
  for _, u in ipairs(units()) do
    local name = fullName(u)
    local isDead = plain(UnitIsDeadOrGhost(u))
    if name and isDead ~= nil then
      if isDead and not dead[name] then
        -- Feign Death: UnitIsDeadOrGhost je false, takže se sem nedostane
        if inCombat == nil then inCombat = anyCombat() end
        dead[name] = now()
        ghost[name] = nil
        log("death", { who = name, fight = inCombat or nil })
      elseif isDead and plain(UnitIsGhost(u)) then
        ghost[name] = true
      elseif not isDead and dead[name] then
        if inCombat == nil then inCombat = anyCombat() end
        -- bez combat logu nevíme kdo, jen jestli na místě (res, soulstone) nebo od hřbitova
        log("alive", { who = name, dead = now() - dead[name], how = ghost[name] and "ghost" or "res",
          fight = inCombat or nil })
        dead[name] = nil
        ghost[name] = nil
      end
    end
    -- levely pollujeme jako smrti: UNIT_LEVEL u ostatních v partě spolehlivě nechodí
    local p = name and run.party[name]
    local lvl = plain(UnitLevel(u))
    if p and lvl and lvl > 0 then
      if p.level and lvl > p.level then log("level", { who = name, level = lvl }) end
      p.level = lvl
    end
  end
end

-- ---------- události ----------

f:SetScript("OnEvent", function(_, ev, ...)
  if ev == "ADDON_LOADED" then
    if ... ~= ADDON then return end
    SvedciKronikaDB = SvedciKronikaDB or {}
    SvedciKronikaDB.runs = SvedciKronikaDB.runs or {}
    local _, _, _, build = GetBuildInfo()
    SvedciKronikaDB.client = build
    C_Timer.NewTicker(1, tick)
  elseif ev == "PLAYER_ENTERING_WORLD" or ev == "ZONE_CHANGED_NEW_AREA" then
    checkZone()
  elseif ev == "GROUP_ROSTER_UPDATE" then
    rememberRoster()
  elseif ev == "PLAYER_REGEN_DISABLED" then
    fighting = true
    log("pull", { mob = pullTarget() })
  elseif ev == "PLAYER_REGEN_ENABLED" then
    fighting = false
    log("calm")
  elseif ev == "ENCOUNTER_START" then
    local _, name = ...
    log("encounter", { name = name })
  elseif ev == "ENCOUNTER_END" then
    local _, name, _, _, success = ...
    if success == 1 then bossKill(name, "encounter") else log("bosswipe", { name = name }) end
  elseif ev == "CHAT_MSG_LOOT" then
    local msg = ...
    if run and msg and msg:find("|Hitem:") then log("loot", { msg = msg }) end
  end
end)

for _, ev in ipairs({ "ADDON_LOADED", "PLAYER_ENTERING_WORLD", "ZONE_CHANGED_NEW_AREA",
  "GROUP_ROSTER_UPDATE", "PLAYER_REGEN_DISABLED", "PLAYER_REGEN_ENABLED", "CHAT_MSG_LOOT",
  "ENCOUNTER_START", "ENCOUNTER_END" }) do
  pcall(f.RegisterEvent, f, ev)
end

-- ---------- /svedci (/kronika má addon WoWF.cz) ----------

SLASH_SVEDCIKRONIKA1 = "/svedci"
SlashCmdList.SVEDCIKRONIKA = function(arg)
  arg = (arg or ""):lower()
  if arg == "start" then
    startRun(GetInstanceInfo() or GetRealZoneText() or "?", true)   -- ruční zápis i mimo instanci (test)
  elseif arg == "log" then
    local ok = startCombatLog()
    SvedciKronikaDB.autolog = ok or nil
    print(ok and "|cff88ccffKronika:|r combat log se zapisuje do souboru; v instanci ho odteď zapnu sám"
      or "|cff88ccffKronika:|r combat log zapnout nejde, zapínej ho ručně přes /combatlog")
  elseif arg == "stop" then
    stopRun()
    print("|cff88ccffKronika:|r zápis ukončen, uloží se při /reload nebo logoutu")
  else
    local db = SvedciKronikaDB
    local _, _, _, build = GetBuildInfo()
    print(("|cff88ccffKronika:|r klient %s, výprav v paměti %d, combat log %s%s"):format(build, #db.runs,
      db.autolog and (combatLogOn() and "se zapisuje" or "vypnutý") or "neověřený (/svedci log)",
      db.autolog and ", zapínám ho sám" or ""))
    if run then
      local deaths = 0
      for _, e in ipairs(run.events) do if e.e == "death" then deaths = deaths + 1 end end
      print(("  teď: %s, %d min, %d smrtí, %d událostí"):format(run.zone, math.floor(rel() / 60),
        deaths, #run.events))
    else
      print("  teď se nic nezapisuje (/svedci start spustí ruční zápis)")
    end
  end
end
