# Golf GTI drive

A 1990 Volkswagen Golf GTI (Mk2, three doors) modelled in Blender from a scale drawing, and a driving game to take it out in.
It is separate from Frontline and shares no files with it.

**Play:** open `index.html` in a browser, on a phone or a computer. It is one file and works offline.

## Driving

| | Touch | Keyboard |
|---|---|---|
| Steer | Slide your left thumb sideways, or use the arrows (Settings) | A / D or left / right |
| Gas, brake | The two pedals; you can roll your thumb from one to the other | W / S or up / down |
| Reverse | Stop, then keep holding the brake | the same |
| Handbrake | Button above the pedals | Space |
| Gears, if set to manual | − and + | Q / E |
| Horn | Tap the middle of the wheel | H |
| Change view | Eye button | C |
| Back on the road | Round arrow | R |
| Headlights | Settings | L |
| Pause | Pause button | Esc or P |

Drag on the scenery to look around. The road is a 4 km loop; a lap counts when you have driven all of it.
Settings has manual gears, arrows instead of the wheel, km/h or mph, driving aids, headlights and sound.

## What is where

| | |
|---|---|
| `reference/` | The drawing the car was measured from |
| `config/car.xml` | Every dimension of the car, its colours and materials |
| `config/game.xml` | Everything in the game: engine, tyres, road, scenery, controls, sound, messages |
| `blender/` | Python that builds the car in Blender from `car.xml` |
| `model/golf-gti-mk2.blend` | The car, with studio lights, four cameras and the drawing as (hidden) reference planes |
| `model/golf-gti-mk2.glb` | The same car for the game or any other 3D program |
| `game/src/` | The game's source: plain JavaScript, HTML and CSS |
| `game/vendor/` | three.js r186 |
| `build.py` | Packs all of it into `index.html` |

The car's measurements and the game's settings are keys in the two XML files, not numbers in the code, and a missing key stops with an error that names it.
What the code still holds is maths and drawing: the outline of a leaf or a timbered wall, the cross-sections of seals and cabin trim.

## Changing it

After a change in `config/game.xml` or `game/src/`:

    python3 golf/build.py

After a change in `config/car.xml`, build the car first. This needs Blender 5.2, either as a Python module
(`pip install bpy` with Python 3.13, which is how it was built) or the program itself (the second line, not tried yet):

    python golf/blender/build_golf.py
    blender -b -P golf/blender/build_golf.py

You can also edit the `.blend` by hand and export it over `golf-gti-mk2.glb`: one mesh called Body, four Wheel meshes and the steering wheel,
with the shading in the AO colour attribute.

`game/vendor/three-entry.js` lists the parts of three.js that are used. To rebuild the bundle after adding one, in that folder:

    npm install --no-save three@0.186.1 esbuild
    npx esbuild three-entry.js --bundle --minify --format=iife --global-name=THREE --outfile=three.min.js

## How close it is

- Length 3985, width 1670, height 1415 and wheelbase 2476 mm, and the track widths, are within 1 mm of the drawing.
- 0 to 100 km/h in 9.7 s and 191 km/h flat out, as [published for the 112 hp 8-valve GTI](https://www.auto-data.net/en/volkswagen-golf-ii-3-door-1.8-gti-8v-112hp-43569).
- The engine's torque curve, gear ratios, springs and tyres are plausible values, not factory data.
- The paints are named after Volkswagen colours and matched by eye.
- The cabin is not on the drawing, so it is simplified.
