# configs

import windy, jsony, std/os

type
  MettascopeConfig* = object
    windowWidth*: int32
    windowHeight*: int32
    vsync*: bool
    theme*: string

proc getConfigPath*(): string =
  ## Returns the config file path for mettascope.
  getConfigHome("mettascope") / "config.json"

proc ensureConfigDir*() =
  ## Creates the config directory if it doesn't exist.
  let configDir = getConfigHome("mettascope")
  if not dirExists(configDir):
    createDir(configDir)

proc saveConfig*(config: MettascopeConfig) =
  ## Saves config to file, creating directory if needed.
  ensureConfigDir()
  writeFile(getConfigPath(), config.toJson())

proc loadConfig*(): MettascopeConfig =
  ## Loads config from file, creates default config if file doesn't exist.
  let configPath = getConfigPath()
  if fileExists(configPath):
    # Load existing config
    let jsonStr = readFile(configPath)
    result = jsonStr.fromJson(MettascopeConfig)
  else:
    # Create default config
    result = MettascopeConfig(
      windowWidth: 1200,
      windowHeight: 800,
      vsync: true,
      theme: "dark"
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
  echo "  vsync: " & $config.vsync
  echo "  theme: \"" & config.theme & "\""

  echo ""
  echo "Config file path: " & getConfigPath()

  # Test config file existence
  if fileExists(getConfigPath()):
    echo "Config file exists!"
    echo "Config file contents: " & readFile(getConfigPath())
  else:
    echo "Config file does not exist (this shouldn't happen)"

  echo ""
  echo "Config system test completed successfully!"
