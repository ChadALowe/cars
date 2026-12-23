// How the ground looks: fields painted once into a big texture, tarmac, verges, the car park and the hills beyond.
const area = { from: `vec2( ${glslNumber(GAME.land.centre[0] - GAME.land.size / 2)}, ${glslNumber(GAME.land.centre[1] - GAME.land.size / 2)} )`, size: glslNumber(GAME.land.size) };
const shadeMap = { value: null }, dapple = { value: null };      // shadeMap: where trees keep the sun off the ground

const SHADE_GLSL = `
  uniform sampler2D shadeMap;
  uniform sampler2D dapple;
  varying vec2 vGround;
  // The map is coarse, so leaf-sized noise breaks up its edges.
  float treeShade( vec2 p ) {
    float open = texture2D( shadeMap, ( p - ${area.from} ) / ${area.size} ).r;
    float leaf = texture2D( dapple, p / ${glslNumber(GAME.shade.leafTile)} ).r - 0.5;
    return smoothstep( 0.2, 0.8, open + leaf * 5.0 * open * ( 1.0 - open ) ) * ${glslNumber(1 - GAME.shade.darkest)} + ${glslNumber(GAME.shade.darkest)};
  }`;

// For anything lying flat on the land: knows its place on the map and gets tree shade.
function onGround(material, name, { vertex = [], fragment = [], uniforms = {} } = {}) {
  return extend(material, name, {
    defines: { SUN_SHADE: 'treeShade( vGround )' },
    uniforms: { shadeMap, dapple, ...uniforms },
    vertex: [['#include <common>', 'varying vec2 vGround;'], ['#include <begin_vertex>', 'vGround = ( modelMatrix * vec4( position, 1.0 ) ).xz;'], ...vertex],
    fragment: [['#include <common>', SHADE_GLSL], ...fragment],
  });
}

function tilingTexture(canvas, { color = false, anisotropy = GAME.quality.anisotropy } = {}) {
  const texture = new THREE.CanvasTexture(canvas);
  texture.wrapS = texture.wrapT = THREE.RepeatWrapping;
  texture.anisotropy = anisotropy;
  if (color) texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

// Grass blades as light and dark strokes around mid grey; it multiplies whatever colour lies under it.
function grassTexture() {
  const G = GAME.grass, size = G.pixels, [canvas, g] = makeCanvas(size, size), rand = randomFrom(G.seed);
  g.fillStyle = 'rgb(116,116,116)';
  g.fillRect(0, 0, size, size);
  g.lineCap = 'round';
  for (let i = 0; i < G.strokes; i++) {
    const x = rand() * size, y = rand() * size, way = rand.range(-1, 1) * 0.9 - Math.PI / 2, long = rand.range(0.012, 0.045) * size;
    const tone = Math.round(lerp(40, 215, rand() ** 1.2));
    g.strokeStyle = `rgba(${tone},${tone},${tone},${rand.range(0.25, 0.6)})`;
    g.lineWidth = rand.range(0.8, 2.2) * size / 512;
    for (const ox of [-size, 0, size]) for (const oy of [-size, 0, size]) {
      const ax = x + ox, ay = y + oy;
      if (ax < -long || ay < -long || ax > size + long || ay > size + long) continue;
      g.beginPath(); g.moveTo(ax, ay); g.lineTo(ax + Math.cos(way) * long, ay + Math.sin(way) * long); g.stroke();
    }
  }
  return tilingTexture(canvas);
}

function dappleTexture() {
  const size = 256, data = new Uint8Array(size * size * 4), wave = makeNoise(GAME.shade.seed);
  for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) {
    let sum = 0, weight = 0.5, cells = 12;
    for (let k = 0; k < 4; k++) { sum += wave.tiled(x / size * cells, y / size * cells, cells) * weight; weight *= 0.55; cells *= 2; }
    const v = clamp(Math.round((sum / 0.98 - 0.5) * 380 + 128), 0, 255);
    data.set([v, v, v, 255], (y * size + x) * 4);
  }
  const texture = new THREE.DataTexture(data, size, size);
  texture.wrapS = texture.wrapT = THREE.RepeatWrapping;
  texture.minFilter = THREE.LinearMipmapLinearFilter;
  texture.magFilter = THREE.LinearFilter;
  texture.generateMipmaps = true;
  texture.needsUpdate = true;
  return texture;
}

// Farm tracks and the village green, drawn as a mask: red = bare track, green = no crops here.
function laneMask(land) {
  const L = GAME.lanes, size = L.pixels, [canvas, g] = makeCanvas(size, size), per = size / land.size, at = ([x, z]) => [(x - land.x0) * per, (z - land.z0) * per], V = GAME.village;
  g.fillStyle = '#000'; g.fillRect(0, 0, size, size);
  g.globalCompositeOperation = 'lighter';
  const green = g.createRadialGradient(...at(V.centre), V.radius * per * 0.8, ...at(V.centre), V.radius * per * 1.25);
  green.addColorStop(0, '#00ff00'); green.addColorStop(1, '#000000');
  g.fillStyle = green; g.fillRect(0, 0, size, size);
  g.lineCap = g.lineJoin = 'round';
  for (const lane of L.paths) for (const [style, wide] of [['#00ff00', L.width * 2.6], ['#ff0000', L.width]]) {
    g.strokeStyle = style; g.lineWidth = wide * per;
    g.beginPath(); lane.forEach((p, i) => (i ? g.lineTo(...at(p)) : g.moveTo(...at(p)))); g.stroke();
  }
  const texture = new THREE.CanvasTexture(canvas);
  texture.flipY = false;
  return texture;
}

// Meadows, crops and field edges seen from above.
function paintLand(renderer, land) {
  const F = GAME.fields, n = land.cells + 1, gaps = new Uint8Array(n * n * 4);
  for (let i = 0; i < n * n; i++) gaps.set([clamp(land.roadGap[i] / F.gapScale * 255, 0, 255), 0, 0, 255], i * 4);
  const gapMap = new THREE.DataTexture(gaps, n, n);
  gapMap.magFilter = gapMap.minFilter = THREE.LinearFilter;
  gapMap.needsUpdate = true;
  let upTo = 0;
  const crops = F.crops.map(crop => {
    upTo += crop.share;
    return `if ( pick < ${upTo.toFixed(4)} ) { crop = ${glslColor(crop.color)}; rows = ${glslNumber(crop.rows)}; }`;
  }).join('\n        else ');
  const material = new THREE.ShaderMaterial({
    uniforms: { gapMap: { value: gapMap }, laneMap: { value: laneMask(land) } }, depthTest: false, depthWrite: false,
    vertexShader: 'varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4( position.xy, 0.0, 1.0 ); }',
    fragmentShader: `
      uniform sampler2D gapMap;
      uniform sampler2D laneMap;
      varying vec2 vUv;
      ${NOISE_GLSL}
      vec2 spot( vec2 cell ) { return cell + 0.5 + ( vec2( hash( cell + 3.7 ), hash( cell + 91.3 ) ) - 0.5 ) * ${glslNumber(F.jitter)}; }
      void main() {
        vec2 p = ${area.from} + vUv * ${area.size};
        float gap = texture2D( gapMap, vUv ).r * ${glslNumber(F.gapScale)};
        float big = fbm( p / 210.0 ), small = fbm( p / 23.0 + 40.0 );
        vec3 meadow = mix( ${glslColor(F.meadow)}, ${glslColor(F.meadowDry)}, smoothstep( 0.32, 0.72, big * 0.6 + small * 0.45 ) );
        // each field is the area closest to one scattered point
        vec2 q = mat2( ${Math.cos(rad(F.turn)).toFixed(5)}, ${Math.sin(rad(F.turn)).toFixed(5)}, ${(-Math.sin(rad(F.turn))).toFixed(5)}, ${Math.cos(rad(F.turn)).toFixed(5)} ) * p / vec2( ${glslNumber(F.size[0])}, ${glslNumber(F.size[1])} );
        vec2 home = floor( q ), mine = home;
        float best = 9.0, next = 9.0;
        for ( int j = -1; j <= 1; j ++ ) for ( int i = -1; i <= 1; i ++ ) {
          vec2 cell = home + vec2( float( i ), float( j ) ), away = abs( spot( cell ) - q );
          float d = max( away.x, away.y );
          if ( d < best ) { next = best; best = d; mine = cell; } else if ( d < next ) next = d;
        }
        float border = ( next - best ) * ${glslNumber(Math.min(...F.size))} * 0.5;
        float pick = hash( mine + 7.7 ), rows = 0.0;
        vec3 crop = meadow;
        ${crops}
        vec2 along = hash( mine + 21.0 ) > 0.5 ? vec2( 1.0, 0.0 ) : vec2( 0.0, 1.0 );
        float across = dot( q * vec2( ${glslNumber(F.size[0])}, ${glslNumber(F.size[1])} ), along );
        crop *= 0.86 + 0.28 * small + rows * sin( across * 6.2831853 / ${glslNumber(F.rowGap)} );
        crop *= 1.0 - rows * 1.6 * smoothstep( 0.93, 0.97, abs( sin( across * 3.1415927 / ${glslNumber(F.tramGap)} ) ) );
        float planted = smoothstep( ${glslNumber(F.fromRoad[0])}, ${glslNumber(F.fromRoad[1])}, gap + ( small - 0.5 ) * 6.0 ) * smoothstep( 2.0, 3.4, border + ( small - 0.5 ) * 2.0 );
        vec2 lane = texture2D( laneMap, vUv ).rg;
        planted *= 1.0 - lane.g;
        border = mix( border, 9.0, lane.g );
        vec3 color = mix( meadow, crop, planted );
        color *= mix( ${glslNumber(F.hedge)}, 1.0, smoothstep( 0.6, 2.4, border + step( gap, ${glslNumber(F.fromRoad[0])} ) * 9.0 ) );
        color *= 0.88 + 0.24 * big;
        color = mix( color, ${glslColor(GAME.lanes.color)} * ( 0.8 + 0.4 * small ), smoothstep( 0.35, 0.75, lane.r + ( small - 0.5 ) * 0.5 ) );
        gl_FragColor = vec4( sqrt( color ), 1.0 );        // stored as square roots: smoother dark tones in 8 bits
      }`,
  });
  const target = new THREE.WebGLRenderTarget(F.pixels, F.pixels, { depthBuffer: false, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter, wrapS: THREE.MirroredRepeatWrapping, wrapT: THREE.MirroredRepeatWrapping, anisotropy: GAME.quality.anisotropy });
  paintTexture(renderer, material, target);
  gapMap.dispose();
  return target.texture;
}

const GROUND_COLOR_GLSL = `
  uniform sampler2D fieldMap;
  uniform sampler2D grassMap;
  vec3 groundColor( vec2 p, float dist ) {
    vec3 base = texture2D( fieldMap, ( p - ${area.from} ) / ${area.size} ).rgb;
    base *= base;
    float near = texture2D( grassMap, p / ${glslNumber(GAME.grass.tile)} ).r;
    float wide = texture2D( grassMap, p.yx / ${glslNumber(GAME.grass.wideTile)} ).r;
    float fine = mix( near, 0.455, smoothstep( ${glslNumber(GAME.grass.fade[0])}, ${glslNumber(GAME.grass.fade[1])}, dist ) );
    return base * ( 0.25 + 1.65 * fine ) * ( 0.7 + 0.66 * wide );
  }`;

function landMeshes(land, fieldMap, grassMap) {
  const material = onGround(new THREE.MeshLambertMaterial(), 'land', {
    uniforms: { fieldMap: { value: fieldMap }, grassMap: { value: grassMap } },
    fragment: [['#include <fog_pars_fragment>', GROUND_COLOR_GLSL], ['#include <map_fragment>', 'diffuseColor.rgb = groundColor( vGround, length( vViewPosition ) );']],
  });
  const group = new THREE.Group(), n = land.cells + 1, C = GAME.land.chunkCells, H = land.height;
  const level = (i, j) => H[clamp(j, 0, land.cells) * n + clamp(i, 0, land.cells)];
  for (let cj = 0; cj < land.cells; cj += C) for (let ci = 0; ci < land.cells; ci += C) {
    const wide = Math.min(C, land.cells - ci), deep = Math.min(C, land.cells - cj), row = wide + 1;
    const position = new Float32Array(row * (deep + 1) * 3), normal = new Float32Array(position.length), index = [];
    for (let j = 0, k = 0; j <= deep; j++) for (let i = 0; i <= wide; i++, k += 3) {
      const gi = ci + i, gj = cj + j;
      position[k] = land.x0 + gi * land.cell; position[k + 1] = level(gi, gj); position[k + 2] = land.z0 + gj * land.cell;
      const gx = (level(gi + 1, gj) - level(gi - 1, gj)) / (2 * land.cell), gz = (level(gi, gj + 1) - level(gi, gj - 1)) / (2 * land.cell), size = Math.hypot(gx, 1, gz);
      normal[k] = -gx / size; normal[k + 1] = 1 / size; normal[k + 2] = -gz / size;
      if (i < wide && j < deep) { const a = j * row + i; index.push(a, a + row, a + 1, a + row + 1, a + 1, a + row); }
    }
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', new THREE.BufferAttribute(position, 3));
    geometry.setAttribute('normal', new THREE.BufferAttribute(normal, 3));
    geometry.setIndex(index);
    const mesh = new THREE.Mesh(geometry, material);
    mesh.receiveShadow = true;
    group.add(mesh);
  }
  return { group, material };
}

// Hills beyond the edge of the drivable land. They reuse the painted fields, mirrored, with woods on the slopes.
function backdrop(land, fieldMap, grassMap) {
  const B = GAME.backdrop, cell = land.size / B.landCells, rings = B.rings, n = B.landCells + rings * 2, wave = makeNoise(B.seed);
  const height = (i, j) => {
    const x = (i - rings) * cell, z = (j - rings) * cell;
    const out = Math.hypot(Math.max(0, -x, x - land.size), Math.max(0, -z, z - land.size));
    return GAME.land.edgeHeight + smoothstep(0, B.riseOver, out) * (B.low + B.high * wave.fbm(x / B.hillLength + 9, z / B.hillLength + 9, 4) ** 1.4);
  };
  const position = [], normal = [], index = [];
  for (let j = 0; j <= n; j++) for (let i = 0; i <= n; i++) {
    position.push(land.x0 + (i - rings) * cell, height(i, j), land.z0 + (j - rings) * cell);
    const gx = (height(i + 1, j) - height(i - 1, j)) / (2 * cell), gz = (height(i, j + 1) - height(i, j - 1)) / (2 * cell), size = Math.hypot(gx, 1, gz);
    normal.push(-gx / size, 1 / size, -gz / size);
    const inside = i >= rings && j >= rings && i < rings + B.landCells && j < rings + B.landCells;
    if (i < n && j < n && !inside) { const a = j * (n + 1) + i; index.push(a, a + n + 1, a + 1, a + n + 2, a + 1, a + n + 1); }
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(position), 3));
  geometry.setAttribute('normal', new THREE.BufferAttribute(new Float32Array(normal), 3));
  geometry.setIndex(index);
  const material = extend(new THREE.MeshLambertMaterial(), 'backdrop', {
    uniforms: { fieldMap: { value: fieldMap }, grassMap: { value: grassMap }, dapple },
    vertex: [['#include <common>', 'varying vec3 vPlace;'], ['#include <begin_vertex>', 'vPlace = position;']],
    fragment: [
      ['#include <common>', 'varying vec3 vPlace;\nuniform sampler2D dapple;'],
      ['#include <fog_pars_fragment>', GROUND_COLOR_GLSL],
      ['#include <map_fragment>', `
        diffuseColor.rgb = groundColor( vPlace.xz, 9999.0 );
        float clump = texture2D( dapple, vPlace.xz / 5200.0 ).r * 0.65 + texture2D( dapple, vPlace.zx / 1300.0 ).r * 0.35;
        float edge = max( abs( vPlace.x - ${glslNumber(land.x0 + land.size / 2)} ), abs( vPlace.z - ${glslNumber(land.z0 + land.size / 2)} ) ) - ${glslNumber(land.size / 2)};
        float woods = smoothstep( ${glslNumber(B.woodsFrom)}, ${glslNumber(B.woodsTo)}, vPlace.y + ( clump - 0.5 ) * 260.0 ) * smoothstep( 0.0, 120.0, edge );
        diffuseColor.rgb = mix( diffuseColor.rgb, ${glslColor(B.woods)} * ( 0.6 + 0.7 * clump ), woods );`]],
  });
  return new THREE.Mesh(geometry, material);
}

// One stretch of road surface from above: tarmac, worn paint and gravelly edges.
function roadTexture() {
  const R = GAME.road, P = R.paint, [width, height] = P.pixels, [canvas, g] = makeCanvas(width, height), rand = randomFrom(P.seed);
  const across = R.width + 2 * R.shoulder, perMetre = width / across, along = height / P.period, wave = makeNoise(P.seed);
  const x = side => (side / across + 0.5) * width;
  const strip = (from, to, style) => { g.fillStyle = style; g.fillRect(x(from), 0, (to - from) * perMetre, height); };
  strip(-across / 2, across / 2, P.asphalt);
  // darker where tyres run
  for (const lane of [-1, 1]) for (const track of [-1, 1]) {
    const middle = lane * R.width / 4 + track * 0.75, fade = g.createLinearGradient(x(middle - 0.5), 0, x(middle + 0.5), 0);
    fade.addColorStop(0, 'rgba(38,38,40,0)'); fade.addColorStop(0.5, 'rgba(38,38,40,0.26)'); fade.addColorStop(1, 'rgba(38,38,40,0)');
    g.fillStyle = fade; g.fillRect(x(middle - 0.5), 0, perMetre, height);
  }
  const half = R.width / 2, line = P.lineWidth;
  strip(half - P.edgeInset - line, half - P.edgeInset, P.white);
  strip(-half + P.edgeInset, -half + P.edgeInset + line, P.white);
  g.fillStyle = P.white; g.fillRect(x(-line / 2), 0, line * perMetre, P.dash * along);

  const pixels = g.getImageData(0, 0, width, height), d = pixels.data, gravel = rgb(P.gravel);
  for (let py = 0; py < height; py++) for (let px = 0; px < width; px++) {
    const k = (py * width + px) * 4, side = Math.abs(px + 0.5 - width / 2) / perMetre - half, grain = rand() + rand() - 1;
    const blotch = wave.tiled(px / width * 8, py / height * 8, 8) - 0.5 + (wave.tiled(px / width * 32, py / height * 32, 32) - 0.5) * 0.6;
    if (side < 0) {
      const paint = d[k] > 150, worn = paint && rand() + blotch * 0.7 > 0.86;
      const tone = worn ? 0.55 : 1 + grain * (paint ? 0.05 : 0.17) + blotch * 0.12;
      for (let c = 0; c < 3; c++) d[k + c] = clamp(d[k + c] * tone, 0, 255);
    } else {
      const tone = 1 + grain * 0.24 + blotch * 0.3, tar = side < 0.12 + blotch * 0.35;
      for (let c = 0; c < 3; c++) d[k + c] = clamp((tar ? d[k + c] : gravel[c]) * tone, 0, 255);
    }
  }
  g.putImageData(pixels, 0, 0);
  const texture = tilingTexture(canvas, { color: true });
  texture.wrapS = THREE.ClampToEdgeWrapping;
  return texture;
}

const rgb = hex => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16));

function roadMeshes(track, map, fieldMap, grassMap) {
  const R = GAME.road, material = onGround(new THREE.MeshStandardMaterial({ map, roughness: R.roughness, metalness: 0 }), 'road', {
    uniforms: { fieldMap: { value: fieldMap }, grassMap: { value: grassMap } },
    // the verge frays into whatever grows beside it
    fragment: [['#include <fog_pars_fragment>', GROUND_COLOR_GLSL], ['#include <map_fragment>', `
      float off = ( abs( vMapUv.x - 0.5 ) * ${glslNumber(track.reach * 2)} - ${glslNumber(track.half)} ) / ${glslNumber(track.shoulder)};
      if ( off > 0.0 ) {
        float grown = smoothstep( 0.12, 0.42, off + ( texture2D( dapple, vGround / 2.3 ).r - 0.5 ) * 1.1 );
        diffuseColor.rgb = mix( diffuseColor.rgb, groundColor( vGround, length( vViewPosition ) ), grown );
      }`]],
  });
  const group = new THREE.Group(), across = track.reach * 2, per = Math.max(1, Math.round(R.chunk / track.step));
  const sides = [1, 0.5, 0].map(t => track.half + t * track.shoulder).concat(track.half / 2, 0, -track.half / 2, ...[0, 0.5, 1].map(t => -track.half - t * track.shoulder));
  const periods = Math.round(track.length / R.paint.period), row = sides.length, place = { i: 0, j: 0, t: 0, side: 0 };
  for (let start = 0; start < track.count; start += per) {
    const rows = Math.min(per, track.count - start) + 1, position = [], normal = [], uv = [], index = [];
    for (let r = 0; r < rows; r++) {
      const i = track.wrap(start + r), dx = track.dx[i], dz = track.dz[i];
      place.i = place.j = i;
      sides.forEach((side, c) => {
        position.push(track.x[i] + dz * side, track.heightAt(place, side), track.z[i] - dx * side);
        const slope = track.slopeAcross(place, side), climb = track.climb[i];
        // driving direction crossed with left
        const nx = climb * -dx - slope * dz, nz = -climb * dz + slope * dx, size = Math.hypot(nx, 1, nz);
        normal.push(nx / size, 1 / size, nz / size);
        uv.push(0.5 - side / across, (start + r) / track.count * periods);
        if (r + 1 < rows && c + 1 < row) { const a = r * row + c; index.push(a, a + 1, a + row, a + row + 1, a + row, a + 1); }
      });
    }
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(position), 3));
    geometry.setAttribute('normal', new THREE.BufferAttribute(new Float32Array(normal), 3));
    geometry.setAttribute('uv', new THREE.BufferAttribute(new Float32Array(uv), 2));
    geometry.setIndex(index);
    const mesh = new THREE.Mesh(geometry, material);
    mesh.receiveShadow = true;
    group.add(mesh);
  }
  return group;
}

// Pieces that lie on the road: cracks sealed with tar, the start line. Each follows the camber.
function layOnRoad(track, pieces, material, lift) {
  const s = new Shape(), place = { i: 0, j: 0, t: 0, side: 0 };
  for (const { from, side, long, wide, uv } of pieces) {
    const rows = Math.max(1, Math.ceil(long / track.step)), columns = Math.max(1, Math.ceil(wide / (track.half / 2))), first = s.count;
    for (let r = 0; r <= rows; r++) for (let c = 0; c <= columns; c++) {
      const across = side + wide * (0.5 - c / columns), at = track.pose(from + long * r / rows, across);
      s.point([at.x, at.y + lift, at.z], [0, 1, 0], [lerp(uv[0], uv[2], c / columns), lerp(uv[1], uv[3], r / rows)]);
      if (r < rows && c < columns) { const a = first + r * (columns + 1) + c, b = a + columns + 1; s.index.push(a, a + 1, b, b + 1, b, a + 1); }
    }
  }
  const mesh = new THREE.Mesh(s.geometry(), material);
  mesh.receiveShadow = true;
  mesh.renderOrder = 1;
  return mesh;
}

function crackMeshes(track) {
  const C = GAME.road.cracks, size = 512, [canvas, g] = makeCanvas(size, size), rand = randomFrom(C.seed), cell = size / 2;
  g.lineJoin = 'round';
  for (let k = 0; k < 4; k++) {
    const x0 = (k % 2) * cell, y0 = Math.floor(k / 2) * cell;
    g.save(); g.beginPath(); g.rect(x0 + 2, y0 + 2, cell - 4, cell - 4); g.clip();
    for (let line = 0; line < 1 + k % 3; line++) {
      let x = x0 + rand.range(0.3, 0.7) * cell, y = y0 + 4;
      g.strokeStyle = 'rgba(24,24,26,0.62)'; g.lineWidth = rand.range(1.4, 2.8);
      g.beginPath(); g.moveTo(x, y);
      while (y < y0 + cell - 8 && rand() > 0.03) { x += rand.range(-6, 6); y += rand.range(5, 14); g.lineTo(x, y); }
      g.stroke();
    }
    g.restore();
  }
  const texture = tilingTexture(canvas, { color: true }), pieces = [];
  for (let i = 0; i < C.count; i++) {
    const long = rand.range(...C.long), wide = long * rand.range(0.5, 1), k = Math.floor(rand() * 4), u = (k % 2) / 2, v = 0.5 - Math.floor(k / 2) / 2, flip = rand() < 0.5;
    const uv = rand() < 0.5 ? [u, v, u + 0.5, v + 0.5] : [u, v + 0.5, u + 0.5, v];
    pieces.push({ from: rand() * track.length, side: rand.range(-1, 1) * (track.half - wide / 2 - 0.5), long: flip ? long : wide, wide: flip ? wide : long * 0.8, uv });
  }
  return layOnRoad(track, pieces, onGround(new THREE.MeshLambertMaterial({ map: texture, transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -2 }), 'decal'), 0.004);
}

// The car park: plain tarmac with painted bays.
function carParkMeshes(land) {
  const pad = land.pad, P = GAME.carPark, size = 512, [canvas, g] = makeCanvas(size, size), rand = randomFrom(P.seed), wave = makeNoise(P.seed), base = rgb(P.asphalt);
  const pixels = g.createImageData(size, size);
  for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) {
    const blotch = wave.tiled(x / size * 6, y / size * 6, 6) - 0.5 + (wave.tiled(x / size * 24, y / size * 24, 24) - 0.5) * 0.6, tone = 1 + (rand() + rand() - 1) * 0.17 + blotch * 0.2;
    pixels.data.set([base[0] * tone, base[1] * tone, base[2] * tone, 255], (y * size + x) * 4);
  }
  g.putImageData(pixels, 0, 0);
  const at = (a, b, lift = 0) => [pad.x + a * pad.cos + b * pad.sin, pad.y + lift, pad.z - a * pad.sin + b * pad.cos], L = pad.halfLong, W = pad.halfWide;
  const slab = new Shape(), lines = new Shape(), group = new THREE.Group();
  const flat = (s, a0, b0, a1, b1, lift, uv) => s.quad([at(a0, b1, lift), at(a1, b1, lift), at(a1, b0, lift), at(a0, b0, lift)], { normal: [0, 1, 0], uv });
  flat(slab, -L, -W, L, W, 0, [[0, 0], [2 * L / P.tile, 0], [2 * L / P.tile, 2 * W / P.tile], [0, 2 * W / P.tile]]);
  // skirt, so the edge of the slab has no gap to the grass
  for (const [a0, b0, a1, b1] of [[-L, W, L, W], [L, W, L, -W], [L, -W, -L, -W], [-L, -W, -L, W]]) slab.quad([at(a0, b0, -0.6), at(a1, b1, -0.6), at(a1, b1), at(a0, b0)]);
  const [bayWide, bayLong] = P.bay, line = P.line;
  for (const [from, to, edge, way] of P.rows) {
    for (let a = from; a <= to + 0.01; a += bayWide) flat(lines, a - line / 2, Math.min(edge, edge + way * bayLong), a + line / 2, Math.max(edge, edge + way * bayLong), 0.006);
    flat(lines, from, edge - line / 2, to, edge + line / 2, 0.006);
  }
  const tarmac = new THREE.Mesh(slab.geometry(), onGround(new THREE.MeshStandardMaterial({ map: tilingTexture(canvas, { color: true }), roughness: GAME.road.roughness }), 'pad'));
  const paint = new THREE.Mesh(lines.geometry(), onGround(new THREE.MeshLambertMaterial({ color: P.paint, polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -2 }), 'padlines'));
  tarmac.receiveShadow = paint.receiveShadow = true;
  group.add(tarmac, paint);
  return group;
}

function startLine(track) {
  const S = GAME.startLine, [canvas, g] = makeCanvas(512, 64), n = S.squares, wide = 512 / n;
  for (let i = 0; i < n; i++) for (let j = 0; j < 2; j++) { g.fillStyle = (i + j) % 2 ? S.dark : S.light; g.fillRect(i * wide, j * 32, wide + 1, 32); }
  const map = new THREE.CanvasTexture(canvas);
  map.colorSpace = THREE.SRGBColorSpace; map.anisotropy = GAME.quality.anisotropy;
  const long = track.half * 2 / n * 2;
  return layOnRoad(track, [{ from: GAME.road.start - long / 2, side: 0, long, wide: track.half * 2, uv: [0, 0, 1, 1] }], onGround(new THREE.MeshLambertMaterial({ map, polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -2 }), 'startline'), 0.006);
}
