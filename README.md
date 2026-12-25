# Golf GTI, CR-X, Supra, Integra and Countach drive

Five cars modelled in Blender from scale drawings, a garage to tune them in, and a driving game to take them out in: a Volkswagen Golf GTI
(Mk2, three doors, 1990), a street-tuned Honda CR-X with a VTEC engine (1990), a tuned Toyota Supra twin turbo (2000), a Honda Integra Type R
with a big rear wing (DC5, 2002) and a Lamborghini Countach (LP5000 Quattrovalvole, 1988).

**Play:** open `index.html` in a browser, on a phone or a computer. It is one file and works offline.
Pick the car and its paint on the start screen, or fit parts to it in the garage. While driving, the pause button has "Change car" and "Garage".

## Driving

| | Touch | Keyboard | Controller |
|---|---|---|---|
| Steer | Slide your left thumb sideways, on the wheel or the stick | A / D or left / right | Left stick, or the cross |
| Gas, brake | The two pedals; you can roll your thumb from one to the other | W / S or up / down | RT / LT, as far as you pull them |
| Reverse | Stop, then keep holding the brake | the same | the same |
| Handbrake | Button above the pedals | Space | A |
| Gears, if set to manual | − and + | Q / E | LB / RB, or X / B |
| Horn | Tap the middle of the wheel, or the horn button | H | Cross down, or press the left stick |
| Change view | Eye button | C | Y |
| Back on the road | Round arrow | R | View (Share, Create) |
| Headlights | Settings | L | Cross up |
| Pause | Pause button | Esc or P | Menu (Options) |

On a phone, "Steer with" in the settings has three sets of controls: the car's wheel, two arrows, or a gamepad with a thumbstick
and round buttons.

A real controller works over Bluetooth or a cable, on phones and computers: press any button to wake it. The menus and the garage work with it too
(the cross or left stick moves, A picks, B goes back, RT revs the engine in the garage), and it shakes when you hit something, if it can.
A browser may keep the sound off until the screen has been touched or a key pressed once. A page that shows the game inside
itself has to allow controllers (`allow="gamepad"`); some browsers need that and some don't. `index.html` opened by itself doesn't need it.
Which button does what, how loose the stick may be and how strong the shaking is are all in `<gamepad>` in `config/game.xml`.

Drag on the scenery to look around. The road is a 4 km loop; a lap counts when you have driven all of it.
Settings has manual gears, km/h or mph, driving aids, headlights and sound.
Each car keeps its own paint, parts and best lap.

They feel different:

- The Golf pulls from low revs and is done at 6,500 rpm.
- The CR-X is lower and stiffer, leans less and holds more in a bend (0.98 against 0.91 g). Above 5,500 rpm its engine changes to a second
  camshaft: more pull, another sound, and the VTEC light in the rev counter. Lift off up there and the exhaust pops.
- The Supra has about 400 hp at the rear wheels. The boost takes a moment to build (the blue arc in the rev counter) and sighs out when you lift off.
  With the driving aids on it stays tidy; without them it slides under power, and you steer into the slide to hold it.
- The Integra lives above 6,000 rpm, where its engine changes to the second camshaft (the i-VTEC light) and pulls on to 8,400. Six short gears
  keep it there, a limited-slip differential drags it out of bends with the gas down, and it holds more in a bend than any of the others (1.06 g).
- The Countach has a 5.2 litre V12 behind the seats and tyres half as wide again at the back as in front. It is the quickest of the five as they come, and the
  heaviest thing to stop. It howls to 7,500 rpm through five long gears, changes them slowly, and spits flames on both sides when you lift off.

## The garage

Tap a kit, or put together your own mix. Every part shows on the car at once, in the garage and on the road.

| | |
|---|---|
| Kits | **Street**: lip, skirts and apron in body colour, a ducktail, twin pipes. **Track**: splitter, blades, diffuser, a big wing and a vented carbon bonnet. **Wide**: bolted arches over deep wheels, down on the ground. |
| Body | Front, sides, rear, wing, arches, bonnet and exhaust one by one; parts in black, body colour or carbon; clear, smoked or dark windows |
| Wheels | Five designs in seven colours, sport tyres or semi slicks, lowered or on coilovers |
| Engine | Three stages for each car, short or long gears, two ways to lose weight |
| Paint | Eight more, on top of the car's own |

Apart from colours and windows, none of it is only for show. Parts weigh something, wings press the car down and cost top speed, slicks are lost on the
grass, and a turbo has to wake up first. The figures over the picture are worked out with the game's own driving model: power, weight, sprint, top speed
and grip at 120 km/h, each with the difference to the standard car. Hold Rev to hear the engine.

| Engine | Standard | | | |
|---|---|---|---|---|
| Golf GTI | 110 hp | Camshaft, 135 | 16 valves, 167 | Turbo kit, 222 |
| CR-X | 174 hp | Header, 191 | Cams, 223 | Turbo kit, 299 |
| Supra | 404 hp | More boost, 485 | Big turbo, 665 | Drag turbo, 981 |
| Integra | 220 hp | Header, 241 | Cams, 270 | Supercharger, 338 |
| Countach | 455 hp | Big carbs, 510 | Race V12, 586 | Twin turbo, 696 |

On two driven wheels more power soon only means more wheelspin: the Supra gets to 100 km/h in 5.2 s with 404 hp, and in 5.0 s with 981, unless you also
give it better tyres. A car that drives differently from standard has best laps of its own.

## What is where

| | |
|---|---|
| `config/golf.xml`, `config/crx.xml`, `config/supra.xml`, `config/integra.xml`, `config/countach.xml` | One file for each car: its dimensions, colours and materials, then how it drives, sounds and looks in the game |
| `config/garage.xml` | The garage: every part, what it does to a car, the kits, wheels, turbos and paints, and the room itself |
| `config/game.xml` | What the cars share on the road: scenery, camera, controls, messages, and the list of cars |
| `blender/` | Python that builds the cars: `golfkit/` has the tools and the Golf, `crxkit/` the CR-X, `suprakit/` the Supra, `integrakit/` the Integra, `countachkit/` the Countach, `tuningkit/` the garage's parts and wheels |
| `model/*.blend` | The cars, with studio lights and four cameras; the Golf's also has its drawing as (hidden) reference planes |
| `model/*.glb` | The same cars for the game or any other 3D program. The body kits are in `*-parts.glb`, the garage's wheels in `garage-wheels.glb` |
| `reference/` | The drawing the Golf was measured from |
| `game/src/` | The game's source: plain JavaScript, HTML and CSS |
| `game/vendor/` | three.js r186 |
| `build.py` | Packs all of it into `index.html`; the models go in deflated and lose nothing by it |

The cars' measurements and the game's settings are keys in the XML files, not numbers in the code, and a missing key stops with an error that names it.
What the code still holds is maths and drawing: the outline of a leaf or a timbered wall, the cross-sections of seals and cabin trim.

## Changing it

After a change in `config/game.xml`, in the second half of a car's file (from `drive` on), in the second half of `config/garage.xml` (from
"for the game" on) or in `game/src/`:

    python3 build.py

After a change in the first half of a car's file, build that car first, and its body kit with it; after one in the first half of `config/garage.xml`,
all of them. This needs Blender 5.2, either as a Python module (`pip install bpy` with Python 3.13, which is how they were built) or the program
itself (the last line, not tried yet):

    python blender/build_golf.py
    python blender/build_crx.py
    python blender/build_supra.py
    python blender/build_integra.py
    python blender/build_countach.py
    python blender/build_garage.py
    blender -b -P blender/build_crx.py

The parts are not drawn for one car each. Their shapes are in `config/garage.xml`, and Blender lays them along the car's own surface, which it finds
with rays; the `kit` key of a car's file says from where to where.

You can also edit a `.blend` by hand and export it over its `.glb`: one mesh called Body, four called Wheel (tyre and brake disc) and four called Rim,
the steering wheel, four Caliper meshes for brakes that stay still behind open wheels, and what the garage may take off as Fitted_wing, Fitted_bonnet,
Fitted_exhaust or Fitted_arches, all with the shading in the AO colour attribute.

For another car, add its XML file, its `.glb` and the one with its parts, and put its name in the `cars` key of `config/game.xml`. Its start card and
touch wheel look like the Golf's until `game/src/style.css` says otherwise.

`game/vendor/three-entry.js` lists the parts of three.js that are used. To rebuild the bundle after adding one, in that folder:

    npm install --no-save three@0.186.1 esbuild
    npx esbuild three-entry.js --bundle --minify --format=iife --global-name=THREE --outfile=three.min.js

## How close they are

These figures are for the cars as they come, timed on a flat, straight road in the game. The garage calculates top speed instead of driving it out, and may
differ by a km/h or two.

**Golf GTI**

- Length 3985, width 1670, height 1415 and wheelbase 2476 mm, and the track widths, are within 1 mm of the drawing.
- 0 to 100 km/h in 9.7 s and 191 km/h flat out, as [published for the 112 hp 8-valve GTI](https://www.auto-data.net/en/volkswagen-golf-ii-3-door-1.8-gti-8v-112hp-43569).
- The engine's torque curve, gear ratios, springs and tyres are plausible values, not factory data.
- The paints are named after Volkswagen colours and matched by eye.

**Honda CR-X**

- It is the second generation with the 1.6 litre VTEC engine, sold from 1989 to 1991 and in Europe also called Civic CRX.
- Length 3800, width 1675, height 1270 and wheelbase 2300 mm, and the gear ratios, are [listed for the Japanese EF8](https://carfromjapan.com/specifications/honda/cr-x/5817108a2afaa2c4b2871c4d).
  [European figures](https://www.auto-data.net/en/honda-crx-ii-ed-ee-1.6-i-16v-vtec-150hp-12377) give 3815 mm.
- The outlines were traced from [this drawing](https://getoutlines.com/blueprints/26038/1990-honda-crx-mk.2-tag-blueprints) (Creative Commons, not included here);
  heights were checked against photographs, since the drawing's front and rear views don't quite agree with them.
- The tuning is made up: 50 mm lower, bronze six-spoke wheels, front splitter, dark bonnet, half cage, bucket seats and about 175 hp instead of 150.
- 0 to 100 km/h in 7.2 s and 232 km/h flat out. Published for the standard car: 7.2 s and 222 km/h.
- The engine cuts out at 8,250 rpm; the published limit is 8,200. Sources disagree on where the second camshaft comes in, from 5,200 to 5,600 rpm; here it is 5,500
  ([Wikipedia](https://en.wikipedia.org/wiki/Honda_B_engine), [Low Offset](https://low-offset.com/honda/b16-engine)).
- Torque curve, springs, tyres and the sound are plausible values, not factory data or recordings.

**Toyota Supra**

- It is the fourth generation (A80) with the 3 litre twin-turbo straight six, as sold in Japan in 2000.
- Length 4520, width 1810, height 1275 and wheelbase 2550 mm are [listed for the Japanese turbo](https://www.auto-data.net/en/toyota-supra-iv-a80-3.0i-24v-turbo-280hp-3455);
  before it is lowered, the model comes within 11 mm of each.
- The body was traced in all four views from [this drawing](https://getoutlines.com/blueprints/3688/2000-toyota-supra-coupe-blueprints) (Creative Commons, not included here)
  and checked against photographs. It follows the traced lines to about 5 mm, and 8 mm along the bumpers.
- The tuning is made up: 32 mm lower, 18-inch wheels, a splitter, side skirts, a diffuser, an intercooler behind the front opening, one big exhaust,
  bucket seats, a boost gauge, and about 400 hp instead of [the 330 of the European car](https://www.auto-data.net/en/toyota-supra-iv-a80-3.0i-24v-t-turbo-330hp-3454).
- 0 to 100 km/h in 5.2 s and 298 km/h flat out. Published for the European car: 5.1 s and 250 km/h. From a standstill the tyres are the limit, not the engine.
- The six gears are [those of the V160 gearbox](https://mkivsupra.net/topic/1375-6-speed-v160-v161-differences).
- The real car's two turbos come in one after the other; here the boost builds as one, from 1,600 rpm to full at 2,900.
- Torque curve, boost, weight split, springs, tyres and the sound are plausible values, not factory data or recordings.

**Honda Integra Type R**

- It is the fourth generation (DC5) with the 2 litre i-VTEC engine, as sold in Japan from 2001.
- Length 4385, width 1725, height 1385 and wheelbase 2570 mm, and the gear ratios, are [Honda's own figures](https://www.honda.co.jp/factbook/auto/INTEGRA/200107/13.html);
  before it is lowered, the model comes within 8 mm of each, bumper to bumper.
- The body and the wing were traced from [this drawing](https://getoutlines.com/blueprints/7512/2002-honda-integra-iv-dc5-type-r-gt-coupe-blueprints) (Creative Commons, not included here).
  Lamps, bonnet, windows, grille and bumpers were then moved to where [Honda's press photographs](https://global.honda/en/newsroom/news/2001/4010702-integra-eng/image_download.html) show them.
- The seats, the steering wheel with its red badge, the dashboard with its silver band, the white dials and the gear knob follow those photographs too,
  mirrored to left-hand drive.
- 220 PS at 8,000 rpm, 206 Nm at 7,000, the change of camshaft at 6,000 and the limit of 8,400 rpm are [Honda's figures](https://www.honda.co.jp/factbook/auto/INTEGRA/200107/07.html);
  the rest of the torque curve, springs, tyres and the sound are plausible values, not factory data or recordings.
- 0 to 100 km/h in 6.4 s and 242 km/h flat out. [Published](https://supercarnostalgia.com/blog/honda-integra-dc5-type-r): 6.4 s to 62 mph (100 km/h) and 150 mph (241 km/h).
- Only the wing and 22 mm less ride height are not standard. White cars have white wheels, all others silver ones, as Honda sold them.

**Lamborghini Countach**

- It is the LP5000 Quattrovalvole as sold in Europe, with six carburettors, the side skirts of the last ones and the optional rear wing.
- The real car is [4140 mm long, 2000 wide and 1070 high](https://www.auto-data.net/en/lamborghini-countach-lp5000-qv-455hp-3073) on a wheelbase of 2500.
  The model is 4132 long, 2026 wide over its arches, and 1075 high without the wing.
- The body was shaped after [a drawing](https://getoutlines.com/blueprints/11005/1988-lamborghini-countach-5000qv-coupe-blueprints) (not included here) and photographs,
  as smooth solids that are cut into panels. It is matched by eye and less exact than the traced cars.
- 455 hp at 7,000 rpm, 500 Nm at 5,200 and the five gears are [published figures](https://www.ultimatecarpage.com/spec/3924/Lamborghini-Countach-LP5000-QV.html).
  Torque curve, weight split, springs, tyres and the sound are plausible values, not factory data or recordings.
- 0 to 100 km/h in 4.6 s and 294 km/h flat out. [Published](https://www.lambocars.com/countach-lp500-quattrovalvole-specs-performance/) times are around 4.8 to 5.2 s, and top speeds around 290 to 295 km/h.

None of the cabins is on the drawings, so all five are simplified.
