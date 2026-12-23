// Puts the whole place together, one step at a time so the loading bar can move.
async function buildWorld(renderer, scene, tell) {
  await tell('Painting the sky');
  const sky = makeSky(renderer);
  scene.add(sky.dome);
  scene.fog = new THREE.Fog(GAME.haze.color);                 // switches the haze on; look.js decides how it looks
  const sun = new THREE.DirectionalLight(GAME.light.sunColor, GAME.light.sunStrength);
  scene.add(sun, sun.target, new THREE.HemisphereLight(GAME.light.skyColor, GAME.light.groundColor, GAME.light.skyStrength));

  await tell('Shaping the land');
  const track = new Track(GAME.road), land = new Land(track, GAME.land), solids = new Solids(), loose = new Loose(land);
  const onPad = (x, z, room) => { const [a, b] = land.padLocal(x, z); return Math.abs(a) < land.pad.halfLong + room && Math.abs(b) < land.pad.halfWide + room; };
  const V = GAME.village, inVillage = (x, z, room) => Math.hypot(x - V.centre[0], z - V.centre[1]) < V.radius + room;

  await tell('Planting trees');
  const trees = chooseTrees(land, track, (x, z, room) => onPad(x, z, room + 3) || inVillage(x, z, room));
  const shadows = [], village = buildVillage(land, solids, shadows), B = GAME.bale;
  for (const [x, z, turn] of B.places) {
    const cos = Math.cos(rad(turn)), sin = Math.sin(rad(turn)), w = B.wide / 2, r = B.radius * 0.85;
    const at = (a, high, b) => [x + a * cos + b * sin, high, z - a * sin + b * cos];
    shadows.push([0, r * 2].flatMap(high => [at(-w, high, r), at(w, high, r), at(w, high, -r), at(-w, high, -r)]));
  }
  const shade = drawShade(land, trees, shadows);
  shadeMap.value = shade.texture;
  dapple.value = dappleTexture();
  scene.add(growTrees(trees, leafTexture()));
  for (const tree of trees) {
    const kind = GAME.trees.kinds[tree.name];
    if (kind.trunk > 0) solids.round(tree.x, tree.z, kind.trunk * tree.size * GAME.solids.trunk, 'tree');
  }
  const verge = growVerge(track, land, (x, z) => onPad(x, z, GAME.verge.fromPad));
  scene.add(verge.group);

  await tell('Laying the road');
  const fieldMap = paintLand(renderer, land), grassMap = grassTexture();
  scene.add(landMeshes(land, fieldMap, grassMap).group, backdrop(land, fieldMap, grassMap));
  scene.add(roadMeshes(track, roadTexture(), fieldMap, grassMap), crackMeshes(track), startLine(track), carParkMeshes(land));
  scene.add(village, buildRoadside(track, land, solids, loose), loose.group);
  scene.traverse(thing => { if (thing.isMesh) { thing.updateMatrixWorld(); thing.matrixAutoUpdate = false; } });
  castCarShadow(sun);
  const place = { scene, reflections: sky.reflections, strength: GAME.reflections.strength, light: sun, from: SUN, distance: GAME.light.carShadow.distance, lightAt: shade.sunAt };
  return { place, sun, track, land, solids, loose, verge };
}
