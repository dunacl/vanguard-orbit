# Vanguard Orbit

A personal analog watch face for the Samsung Galaxy Watch8 Classic, in a retro space-program style.
A star orbits the dial once a minute, the planet at the centre doubles as the battery gauge, and
its moon shows tonight's lunar phase.

Built with [Watch Face Format](https://developer.android.com/training/wearables/wff) (WFF) v2:
no app code, only an XML watch face plus images and fonts.

| Design preview | On the watch |
|:---:|:---:|
| <img src="images/preview.png" width="320" alt="Rendered preview of the watch face at 10:08"> | <img src="images/on-watch.png" width="320" alt="Screenshot from a Galaxy Watch8 Classic showing the face with live data"> |

<img src="images/details.png" alt="The orbiting star and the eight moon phase images">

## What's on the face

| Element | Data source |
|---|---|
| Hour and minute hands | `[HOUR_0_11]`, `[MINUTE]`, `[SECOND]` |
| Star orbiting once a minute, with a springy step each second | `[SECOND]` |
| Minute ticks turning gold toward the daily step goal (each tick is 1/60 of the goal) | `[STEP_PERCENT]` |
| Today's step count, in gold next to the battery % | `[STEP_COUNT]` |
| Planet that drains with the battery (crimson under 15%), % below it | `[BATTERY_PERCENT]` |
| Moon on the planet's ring, live phase (Southern Hemisphere view) | `[MOON_PHASE_POSITION]` |
| BIO readout at 9, tap to open Samsung Health heart rate | `[HEART_RATE]` |
| ATM readout at 3 (temperature, high/low), tap to open Weather | `[WEATHER.*]` |
| Level marks at 3 and 9 that lean slightly with the wrist | `[ACCELEROMETER_ANGLE_X]` |
| Date at 6, in the watch's language | `[DAY_OF_WEEK_S]`, `[DAY]`, `[MONTH_S]` |

Heart rate and weather show `--` until the watch has a reading. Always-on mode drops the star,
readouts, minor ticks and colors, and shows outline hands with dimmed hour ticks on black.

### Customize

Long-press the watch face and tap **Customize** (Personalizar). Labels are in English and Spanish.

| Setting | Options | Default |
|---|---|---|
| Color theme | Vanguard, Nebula, Glacier, Ember, Mono | Vanguard |
| Level marks | on, or off to show the 3 and 9 numerals instead | on |
| Heart rate and weather | on / off | on |
| Step ticks | on / off (off also hides the step count) | on |
| Southern Hemisphere moon | on / off (off lights the moon the northern way) | on |

### Palette

| Role | Color |
|---|---|
| Ink (hands, numerals) | `#F4F5F7` |
| Crimson (12 marker, minute tip, low battery) | `#C72138` |
| Orange (planet ring, star trail, level marks) | `#E06236` |
| Gold (moon, step ticks) | `#D7A64B` |
| Navy (planet, orbit) | `#304C7A` |
| Dial | `#0B111C` |

That's the Vanguard theme. Each theme swaps the crimson, orange, gold and navy roles; the dial,
hands, numerals and star stay the same. Themes are defined in `THEMES` in `tools/generate.py`.

## Project layout

```
tools/generate.py                    source of truth: design tokens and geometry
app/src/main/res/raw/watchface.xml   generated watch face (do not hand-edit)
app/src/main/res/drawable/           generated star, moon phases (south and north), setting icons, preview
app/src/main/res/font/               Barlow Condensed SemiBold, JetBrains Mono
app/src/main/res/xml/watch_face_info.xml
app/src/main/AndroidManifest.xml     declares WFF version 2, hasCode=false
images/                              pictures used by this README
licenses/                            font licenses (SIL Open Font License 1.1)
```

## Change the design

Edit the tokens at the top of `tools/generate.py` (`THEMES`, `SWITCHES`, colors, sizes), then
regenerate. This needs `rsvg-convert` (librsvg) for the images.

```sh
python3 tools/generate.py
```

The generated XML can be checked against Google's WFF v2 schema from
[google/watchface](https://github.com/google/watchface) before building.

## Build and install

Requirements: JDK 17 or newer, and the Android SDK (platform 36, build-tools, platform-tools)
with its path in `local.properties`:

```properties
sdk.dir=/Users/<you>/Library/Android/sdk
```

Build:

```sh
./gradlew :app:assembleRelease   # app/build/outputs/apk/release/app-release.apk, about 280 KB
```

Install over Wi-Fi. On the watch, enable Developer options, then ADB debugging and Wireless
debugging. The watch and the computer must be on the same network.

```sh
adb pair <watch-ip>:<pairing-port> <6-digit-code>   # once, from "Pair new device"
adb mdns services                                   # shows the current connect port
adb connect <watch-ip>:<connect-port>
adb install -r app/build/outputs/apk/release/app-release.apk
```

A sideloaded watch face may not appear in the Samsung watch face picker. Apply it directly;
after that it stays in the list:

```sh
adb shell am broadcast -a com.google.android.wearable.app.DEBUG_SURFACE \
  --es operation set-watchface --es watchFaceId dev.personal.vanguardorbit
```

Turn Wireless debugging off when you're done: it uses battery, and its ports change each time
it's turned back on.

## Notes

- `gradle.properties` sets `android.builtInKotlin=false`. AGP 9 otherwise adds the Kotlin standard
  library, and a WFF watch face must ship without code.
- The level marks follow a third of the wrist tilt, capped at ±10°. Following the full tilt made
  them swing by almost an hour mark.
- The star's step from 59 s to 0 s uses `angleDirection="CLOCKWISE"` so it keeps moving forward.
- `[MOON_PHASE_POSITION]` 0 is treated as the new moon.
- Weather high/low use `[WEATHER.DAYS.0.TEMPERATURE_HIGH]` and `_LOW`. The shorter
  `[WEATHER.TEMPERATURE_HIGH]` passes the schema, but the Samsung runtime rejects it, which hid the
  line and made the Customize screen hang.
- Tap actions: heart rate uses the WFF `HEALTH_HEART_RATE` shortcut. Weather has no shortcut, so the
  pod launches Samsung's `com.samsung.android.watch.weather/.ui.WeatherActivity` directly; on a
  watch without that app the tap does nothing.
- Memory: passes Google's [memory footprint evaluator](https://github.com/google/watchface/tree/main/play-validations)
  with about 0.4 MB active (limit 100 MB) and 1.6 MB ambient (limit 10 MB).

## License

The code, watch face XML and generated images are released under the [MIT License](LICENSE).

The bundled fonts are not covered by it: Barlow Condensed (The Barlow Project Authors) and
JetBrains Mono (The JetBrains Mono Project Authors) are under the SIL Open Font License 1.1,
see `licenses/`.

This watch face is a personal project and is not affiliated with or endorsed by any game or studio.
