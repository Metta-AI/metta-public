import
  std/strutils,
  silky, chroma, vmath,
  common

const
  FooterColor = parseHtmlColor("#273646").rgbx
  Speeds = [1.0, 5.0, 10.0, 50.0, 100.0, 1000.0]

proc drawFooter*(pos, size: Vec2) =
  ribbon(pos, size, FooterColor):

    let pos = sk.pos
    let size = sk.size

    sk.at = pos + vec2(16, 16)
    group(vec2(0, 0), LeftToRight):
      clickableIcon("ui/rewindToStart", step != 0, "Rewind to start"):
        step = 0
        stepFloat = step.float32
      clickableIcon("ui/stepBack", step > 0, "Step back"):
        step -= 1
        step = clamp(step, 0, replay.maxSteps - 1)
        stepFloat = step.float32
      if play:
        clickableIcon("ui/pause", true, "Pause"):
          play = false
      else:
        clickableIcon("ui/play", true, "Play"):
          play = true
      clickableIcon("ui/stepForward", step < replay.maxSteps - 1, "Step forward"):
        step += 1
        if step > replay.maxSteps - 1:
          requestPython = true
        step = clamp(step, 0, replay.maxSteps - 1)
        stepFloat = step.float32
      clickableIcon("ui/rewindToEnd", step != replay.maxSteps - 1, "Fast-forward to end"):
        step = replay.maxSteps - 1
        stepFloat = step.float32

    sk.at = pos + vec2(size.x/2 - 120, 16)
    group(vec2(0, 0), LeftToRight):
      for i, speed in Speeds:
        if i == 0:
          clickableIcon("ui/turtle", playSpeed >= speed, "Speed ×1"):
            playSpeed = speed
        elif i == len(Speeds) - 1:
          clickableIcon("ui/rabbit", playSpeed >= speed, "Speed ×1000"):
            playSpeed = speed
        else:
          clickableIcon("ui/speed", playSpeed >= speed, "Speed ×" & $int(speed)):
            playSpeed = speed

    sk.at = pos + vec2(size.x - 240, 16)
    group(vec2(0, 0), LeftToRight):
      clickableIcon("ui/tack", settings.lockFocus, "Lock focus"):
        settings.lockFocus = not settings.lockFocus
      clickableIcon("ui/heart", settings.showResources, "Show resources"):
        settings.showResources = not settings.showResources
      clickableIcon("ui/grid", settings.showGrid, "Show grid"):
        settings.showGrid = not settings.showGrid
      clickableIcon("ui/eye", settings.showVisualRange, "Show visual range"):
        settings.showVisualRange = not settings.showVisualRange
      clickableIcon("ui/cloud", settings.showFogOfWar, "Show fog of war"):
        settings.showFogOfWar = not settings.showFogOfWar
      clickableIcon("ui/heatmap", settings.showHeatmap, "Show heatmap"):
        settings.showHeatmap = not settings.showHeatmap
