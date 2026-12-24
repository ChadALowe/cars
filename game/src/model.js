// Unpacks a Blender model that build.py put in the page, and gives each part its material. What is unpacked is kept.
function readModel(name) {
  if (readModel.kept.has(name)) return readModel.kept.get(name);
  const layout = JSON.parse(document.getElementById(`${name}-layout`).textContent);
  const holder = document.getElementById(`${name}-model`);
  const text = atob(holder.textContent);
  holder.remove();                                        // the text version is no longer needed
  const packed = new Uint8Array(text.length);
  for (let i = 0; i < text.length; i++) packed[i] = text.charCodeAt(i);
  const bytes = inflate(packed, layout.bytes);

  // Numbers of 16 bits were stored as differences, the low bytes together and then the high ones: undoes spread() of build.py.
  const gather = (at, items, width, out) => {
    for (let k = 0; k < width; k++, at += items * 2) for (let i = 0, value = 0; i < items; i++) out[i * width + k] = value = value + (bytes[at + i] | bytes[at + items + i] << 8) & 65535;
    return out;
  };

  const geometry = part => {
    const { verts, low, size } = part;
    let at = part.at, dark = 0;
    const steps = gather(at, verts, 3, new Uint16Array(verts * 3)); at += verts * 6;
    const folded = gather(at, verts, 2, new Int16Array(verts * 2)); at += verts * 4;
    const ao = bytes.subarray(at, at += verts);
    const position = new Float32Array(verts * 3), normal = new Float32Array(verts * 3), shade = new Float32Array(verts);
    for (let i = 0; i < verts; i++) {
      for (let k = 0; k < 3; k++) position[i * 3 + k] = low[k] + steps[i * 3 + k] / 65535 * size[k];
      let x = folded[i * 2] / 32767, y = folded[i * 2 + 1] / 32767;
      const z = 1 - Math.abs(x) - Math.abs(y);
      if (z < 0) [x, y] = [(1 - Math.abs(y)) * Math.sign(x || 1), (1 - Math.abs(x)) * Math.sign(y || 1)];
      const long = Math.hypot(x, y, z);
      normal.set([x / long, y / long, z / long], i * 3);
      shade[i] = (dark = dark + ao[i] & 255) / 255;
    }
    const result = new THREE.BufferGeometry();
    result.setAttribute('position', new THREE.BufferAttribute(position, 3));
    result.setAttribute('normal', new THREE.BufferAttribute(normal, 3));
    result.setAttribute('shade', new THREE.BufferAttribute(shade, 1));
    result.setIndex(new THREE.BufferAttribute(gather(at, part.count / 3, 3, new Uint16Array(part.count)), 1));
    result.computeBoundingSphere();
    return result;
  };
  const meshes = {};
  for (const [name, parts] of Object.entries(layout.meshes)) meshes[name] = parts.map(part => ({ material: part.material, geometry: geometry(part) }));
  const model = { nodes: layout.nodes, meshes };
  readModel.kept.set(name, model);
  return model;
}
readModel.kept = new Map();

// Woven carbon: strands that go over two and under two, laid on whichever side of the part faces out. Too fine to draw far away, it fades to an even grey.
const WEAVE_GLSL = `
  float weave( vec3 place, vec3 facing, float strand ) {
    vec3 way = abs( facing );
    vec2 p = ( way.y > max( way.x, way.z ) ? place.xz : way.x > way.z ? place.zy : place.xy ) / strand;
    vec2 blur = fwidth( p ), cell = floor( p ), at = fract( p ) - 0.5;
    float over = step( 2.0, mod( cell.x + cell.y, 4.0 ) ), round = 1.0 - 1.4 * pow( over > 0.5 ? at.x : at.y, 2.0 );
    return mix( mix( ${glslNumber(GARAGE.weave.dark)}, ${glslNumber(GARAGE.weave.light)}, over ) * round, ${glslNumber(GARAGE.weave.far)}, smoothstep( 0.25, 0.8, max( blur.x, blur.y ) ) );
  }`;

// The materials from an XML file, lit by the reflections around the car, the sun, and the contact shading baked in Blender.
function carMaterials(materials, reflections, sunOnCar) {
  const set = {};
  for (const [name, m] of Object.entries(materials)) {
    const coated = 'coat' in m, clear = 'alpha' in m, woven = 'weave' in m;
    const material = new (coated ? THREE.MeshPhysicalMaterial : THREE.MeshStandardMaterial)({
      color: m.color, metalness: m.metallic, roughness: m.roughness, envMap: reflections, envMapIntensity: GAME.reflections.strength,
      transparent: clear, opacity: clear ? m.alpha : 1, depthWrite: !clear,
    });
    if (coated) { material.clearcoat = m.coat; material.clearcoatRoughness = GAME.reflections.coatRoughness; }
    const fragment = [
      ['#include <common>', 'uniform float sunOnCar;\nvarying float vShade;'],
      ['#include <aomap_fragment>', `
        reflectedLight.directDiffuse *= mix( 1.0, vShade, ${glslNumber(GAME.reflections.shadeOnSun)} );
        reflectedLight.indirectDiffuse *= vShade;
        reflectedLight.indirectSpecular *= computeSpecularOcclusion( saturate( dot( geometryNormal, geometryViewDir ) ), vShade, material.roughness );
        #ifdef USE_CLEARCOAT
          clearcoatSpecularIndirect *= vShade;
        #endif`],
    ];
    // Reflections on glass stay bright even where the glass itself is nearly clear.
    if (clear) fragment.push(['#include <transmission_fragment>', `
        float shine = saturate( max( totalSpecular.r, max( totalSpecular.g, totalSpecular.b ) ) );
        float cover = diffuseColor.a + ( 1.0 - diffuseColor.a ) * shine;
        totalDiffuse *= diffuseColor.a / max( cover, 0.001 );
        totalSpecular /= max( cover, 0.001 );
        diffuseColor.a = cover;`]);
    const vertex = [['#include <common>', 'attribute float shade;\nvarying float vShade;'], ['#include <begin_vertex>', 'vShade = shade;']];
    if (woven) {
      vertex[0][1] += '\nvarying vec3 vPlace, vFacing;'; vertex[1][1] += '\nvPlace = position; vFacing = normal;';
      fragment[0][1] += `\nvarying vec3 vPlace, vFacing;\n${WEAVE_GLSL}`;
      fragment.push(['#include <color_fragment>', `diffuseColor.rgb *= weave( vPlace, vFacing, ${glslNumber(m.weave)} );`]);
    }
    set[name] = extend(material, `car-${coated}-${clear}-${woven ? m.weave : ''}`, { defines: { SUN_SHADE: 'sunOnCar', NO_SKY_LIGHT: '' }, uniforms: { sunOnCar }, vertex, fragment });
  }
  return set;
}
