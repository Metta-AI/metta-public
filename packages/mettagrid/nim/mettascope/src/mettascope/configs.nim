# configs

import windy, jsony, panels, tables, common

type
  SettingsConfig* = object
    showFogOfWar*: bool
    showVisualRange*: bool
    showGrid*: bool
    showResources*: bool
    showObservations*: int
    lockFocus*: bool

  AreaLayoutConfig* = object
    layout*: AreaLayout
    split*: float32
    areas*: seq[AreaLayoutConfig]
    panelNames*: seq[string]
    selectedPanelNum*: int

  MettascopeConfig* = object
    windowWidth*: int32
    windowHeight*: int32
    panelLayout*: AreaLayoutConfig
    playSpeed*: float32
    settings*: SettingsConfig

proc serializeArea*(area: Area): AreaLayoutConfig =
  ## Convert an Area tree to a serializable config format.
  result.layout = area.layout
  result.split = area.split
  result.selectedPanelNum = area.selectedPanelNum

  # Serialize panel names
  for panel in area.panels:
    result.panelNames.add(panel.name)

  # Recursively serialize child areas
  for subArea in area.areas:
    result.areas.add(serializeArea(subArea))

type PanelDrawProc = proc(panel: Panel, frameId: string, contentPos: Vec2, contentSize: Vec2)

proc deserializeArea*(config: AreaLayoutConfig, panelDrawMap: Table[string, PanelDrawProc]): Area =
  ## Rebuild an Area tree from a config format.
  result = Area()
  result.selectedPanelNum = config.selectedPanelNum

  # Rebuild panels from names
  for name in config.panelNames:
    if panelDrawMap.hasKey(name):
      let panel = Panel(name: name, parentArea: result, draw: panelDrawMap[name])
      result.panels.add(panel)

  # Recursively rebuild child areas
  for subConfig in config.areas:
    let subArea = deserializeArea(subConfig, panelDrawMap)
    result.areas.add(subArea)

  # Validate structure: area should have either panels OR child areas, not both
  if result.panels.len > 0 and result.areas.len > 0:
    raise newException(ValueError, "Area cannot have both panels and child areas")

  # Set layout and split only if area has child areas
  # Areas with child areas must have exactly 2 children
  if result.areas.len > 0:
    if result.areas.len != 2:
      raise newException(ValueError, "Area with child areas must have exactly 2 children, got " & $result.areas.len)
    result.layout = config.layout
    result.split = clamp(config.split, 0.1, 0.9)
  # Areas with only panels don't need layout/split - leave layout as default

proc validateAreaStructure*(area: Area, isRoot: bool = true): bool =
  ## Validate that an Area tree has correct structure.
  ## Returns true if valid, false otherwise.
  if area.isNil:
    return false

  # Root area must have child areas, not panels directly
  if isRoot:
    if area.areas.len == 0:
      return false
    if area.panels.len > 0:
      return false

  # Check for invalid combinations first
  if area.panels.len > 0 and area.areas.len > 0:
    return false

  # Areas with child areas must have exactly 2 children
  if area.areas.len > 0:
    if area.areas.len != 2:
      return false
    # Validate child areas recursively
    for subArea in area.areas:
      if not validateAreaStructure(subArea, false):
        return false
    return true
  
  # Areas with panels should not have child areas (already checked above)
  if area.panels.len > 0:
    return true
  
  # Empty areas are invalid
  return false

proc saveConfig*(config: MettascopeConfig) =
  ## Saves config to file.
  echo config.toJson()
  setConfig("mettascope", "config.json", config.toJson())

proc loadConfig*(): MettascopeConfig =
  ## Loads config from file, creates default config if file doesn't exist.
  let jsonStr = getConfig("mettascope", "config.json")
  if jsonStr != "":
    # Load existing config
    result = jsonStr.fromJson(MettascopeConfig)
  else:
    # Create default config
    result = MettascopeConfig(
      windowWidth: 1200,
      windowHeight: 800,
      playSpeed: 10.0,
      settings: SettingsConfig(
        showFogOfWar: false,
        showVisualRange: true,
        showGrid: true,
        showResources: true,
        showObservations: -1,
        lockFocus: false
      )
    )
    # Save the default config
    saveConfig(result)

proc applyUIState*(config: MettascopeConfig) =
  ## Apply the loaded UI state from config to global variables.
  playSpeed = config.playSpeed
  settings.showFogOfWar = config.settings.showFogOfWar
  settings.showVisualRange = config.settings.showVisualRange
  settings.showGrid = config.settings.showGrid
  settings.showResources = config.settings.showResources
  settings.showObservations = config.settings.showObservations
  settings.lockFocus = config.settings.lockFocus

proc saveUIState*() =
  ## Save the current UI state to config.
  var config = loadConfig()
  config.playSpeed = playSpeed
  config.settings.showFogOfWar = settings.showFogOfWar
  config.settings.showVisualRange = settings.showVisualRange
  config.settings.showGrid = settings.showGrid
  config.settings.showResources = settings.showResources
  config.settings.showObservations = settings.showObservations
  config.settings.lockFocus = settings.lockFocus
  saveConfig(config)

when isMainModule:
  echo "Testing Mettascope Config System"
  echo "================================="

  # Test loading config
  echo "Loading config..."
  let config = loadConfig()

  echo ""
  echo "Current config values:"
  echo "  windowWidth: " & $config.windowWidth
  echo "  windowHeight: " & $config.windowHeight
  echo "  panelLayout layout: " & $config.panelLayout.layout
  echo "  panelLayout split: " & $config.panelLayout.split
  echo "  panelLayout areas: " & $config.panelLayout.areas.len
  echo "  panelLayout panelNames: " & $config.panelLayout.panelNames.len

  echo ""
  echo "Config system test completed successfully!"
