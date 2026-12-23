// Unpacks a car's Blender model that build.py put in the page, and gives each part its material.
function readModel(name) {
  const layout = JSON.parse(document.getElementById(`${name}-layout`).textContent);
  const holder = document.getElementById(`${name}-model`);
  const text = atob(holder.textContent);
  holder.remove();                                        // the text version is no longer needed
  const bytes = new Uint8Array(text.length);
  for (let i = 0; i < text.length; i++) bytes[i] = text.charCodeAt(i);

  const geometry = part => {
    const { verts, low, size } = part;
    let at = part.at;
    const steps = new Uint16Array(bytes.buffer, at, verts * 3); at += verts * 6;
    const folded = new Int16Array(bytes.buffer, at, verts * 2); at += verts * 4;
    const ao = new Uint8Array(bytes.buffer, at, verts); at += verts + (verts % 2);
    const position = new Float32Array(verts * 3), normal = new Float32Array(verts * 3), shade = new Float32Array(verts);
    for (let i = 0; i < verts; i++) {
      for (let k = 0; k < 3; k++) position[i * 3 + k] = low[k] + steps[i * 3 + k] / 65535 * size[k];
      let x = folded[i * 2] / 32767, y = folded[i * 2 + 1] / 32767;
      const z = 1 - Math.abs(x) - Math.abs(y);
      if (z < 0) [x, y] = [(1 - Math.abs(y)) * Math.sign(x || 1), (1 - Math.abs(x)) * Math.sign(y || 1)];
      const long = Math.hypot(x, y, z);
      normal.set([x / long, y / long, z / long], i * 3);
      shade[i] = ao[i] / 255;
    }
    const result = new THREE.BufferGeometry();
    result.setAttribute('position', new THREE.BufferAttribute(position, 3));
    result.setAttribute('normal', new THREE.BufferAttribute(normal, 3));
    result.setAttribute('shade', new THREE.BufferAttribute(shade, 1));
    result.setIndex(new THREE.BufferAttribute(new Uint16Array(bytes.buffer, at, part.count).slice(), 1));
    result.computeBoundingSphere();
    return result;
  };
  const meshes = {};
  for (const [name, parts] of Object.entries(layout.meshes)) meshes[name] = parts.map(part => ({ material: part.material, geometry: geometry(part) }));
  return { nodes: layout.nodes, meshes };
}

// The materials from a car's XML file, lit by the sky reflections, the sun, and the contact shading baked in Blender.
function carMaterials(materials, reflections) {
  const sunOnCar = { value: 1 }, set = {};
  for (const [name, m] of Object.entries(materials)) {
    const coated = 'coat' in m, clear = 'alpha' in m;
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
    set[name] = extend(material, `car-${coated}-${clear}`, {
      defines: { SUN_SHADE: 'sunOnCar', NO_SKY_LIGHT: '' },
      uniforms: { sunOnCar },
      vertex: [['#include <common>', 'attribute float shade;\nvarying float vShade;'], ['#include <begin_vertex>', 'vShade = shade;']],
      fragment,
    });
  }
  return { set, sunOnCar };
}
