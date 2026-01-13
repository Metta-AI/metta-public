# configs

import windy, jsony

type
  MettascopeConfig* = object
    windowWidth*: int32
    windowHeight*: int32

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

  echo ""
  echo "Config system test completed successfully!"
