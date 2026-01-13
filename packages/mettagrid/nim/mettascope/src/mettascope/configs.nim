# configs

import windy, jsony, panels, tables

type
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

proc deserializeArea*(config: AreaLayoutConfig, panelDrawMap: Table[string, PanelDrawProc], depth: int = 0): Area =
  ## Rebuild an Area tree from a config format.
  var indent = ""
  for i in 0 ..< depth:
    indent &= "  "
  
  result = Area()
  result.selectedPanelNum = config.selectedPanelNum

  echo indent, "deserializeArea: depth=", depth, " panelNames=", config.panelNames.len, " areas=", config.areas.len

  # Rebuild panels from names
  for name in config.panelNames:
    if panelDrawMap.hasKey(name):
      let panel = Panel(name: name, parentArea: result, draw: panelDrawMap[name])
      result.panels.add(panel)
      echo indent, "  Created panel: ", name
    else:
      echo indent, "  WARNING: Panel '", name, "' not found in PanelDrawMap"

  # Recursively rebuild child areas
  for i, subConfig in config.areas:
    echo indent, "  Deserializing child area ", i
    let subArea = deserializeArea(subConfig, panelDrawMap, depth + 1)
    result.areas.add(subArea)

  echo indent, "  Result: areas=", result.areas.len, " panels=", result.panels.len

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

proc validateAreaStructure*(area: Area, isRoot: bool = true, depth: int = 0): bool =
  ## Validate that an Area tree has correct structure.
  ## Returns true if valid, false otherwise.
  var indent = ""
  for i in 0 ..< depth:
    indent &= "  "
  
  if area.isNil:
    echo indent, "Validation failed: area is nil at depth ", depth
    return false

  echo indent, "validateAreaStructure: depth=", depth, " isRoot=", isRoot, " areas.len=", area.areas.len, " panels.len=", area.panels.len

  # Root area must have child areas, not panels directly
  if isRoot:
    if area.areas.len == 0:
      echo indent, "  FAIL: Root area has no child areas"
      return false
    if area.panels.len > 0:
      echo indent, "  FAIL: Root area has panels (should only have child areas)"
      return false

  # Check for invalid combinations first
  if area.panels.len > 0 and area.areas.len > 0:
    echo indent, "  FAIL: Area has both panels (", area.panels.len, ") and child areas (", area.areas.len, ")"
    return false

  # Areas with child areas must have exactly 2 children
  if area.areas.len > 0:
    if area.areas.len != 2:
      echo indent, "  FAIL: Area has ", area.areas.len, " child areas (must be exactly 2)"
      return false
    # Validate child areas recursively
    for i, subArea in area.areas:
      echo indent, "  Validating child area ", i
      if not validateAreaStructure(subArea, false, depth + 1):
        echo indent, "  FAIL: Child area ", i, " failed validation"
        return false
    echo indent, "  OK: Area with ", area.areas.len, " child areas validated"
    return true
  
  # Areas with panels should not have child areas (already checked above)
  if area.panels.len > 0:
    echo indent, "  OK: Leaf area with ", area.panels.len, " panels"
    return true
  
  # Empty areas are invalid
  echo indent, "  FAIL: Area is empty (no areas and no panels) at depth ", depth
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
      windowHeight: 800
    )
    # Save the default config
    saveConfig(result)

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
