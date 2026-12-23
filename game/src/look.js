// Light, haze and shade shared by every material in the scene.
const SUN = (() => {
  const azimuth = rad(GAME.light.sunAzimuth), height = rad(GAME.light.sunHeight);
  return new THREE.Vector3(Math.sin(azimuth) * Math.cos(height), Math.sin(height), Math.cos(azimuth) * Math.cos(height));
})();

const glslNumber = v => (Number.isInteger(v) ? v.toFixed(1) : String(v));
const glslVector = v => `vec3( ${[v.x, v.y, v.z].map(n => n.toFixed(6)).join(', ')} )`;
const glslColor = hex => { const c = new THREE.Color(hex); return `vec3( ${[c.r, c.g, c.b].map(n => n.toFixed(6)).join(', ')} )`; };

// Distant things fade into the colour of the sky behind them, warmer towards the sun.
const AIR_GLSL = `
  const vec3 SUN_DIR = ${glslVector(SUN)};
  vec3 hazeColor( vec3 ray ) {
    float towards = max( dot( ray, SUN_DIR ), 0.0 );
    return mix( ${glslColor(GAME.haze.color)}, ${glslColor(GAME.haze.sunColor)}, pow( towards, ${glslNumber(GAME.haze.sunFocus)} ) );
  }
  vec3 addHaze( vec3 color, vec3 ray ) {
    float dist = length( ray );
    float amount = 1.0 - exp( - pow( dist / ${glslNumber(GAME.haze.distance)}, ${glslNumber(GAME.haze.power)} ) );
    return mix( color, hazeColor( ray / dist ), amount );
  }`;

const NOISE_GLSL = `
  float hash( vec2 p ) { vec3 q = fract( vec3( p.xyx ) * 0.1031 ); q += dot( q, q.yzx + 33.33 ); return fract( ( q.x + q.y ) * q.z ); }
  float noise( vec2 p ) {
    vec2 i = floor( p ), f = fract( p );
    f = f * f * ( 3.0 - 2.0 * f );
    return mix( mix( hash( i ), hash( i + vec2( 1.0, 0.0 ) ), f.x ), mix( hash( i + vec2( 0.0, 1.0 ) ), hash( i + vec2( 1.0, 1.0 ) ), f.x ), f.y );
  }
  float fbm( vec2 p ) {
    float sum = 0.0, size = 0.5;
    for ( int i = 0; i < 6; i ++ ) { sum += noise( p ) * size; size *= 0.5; p = mat2( 1.6, 1.2, -1.2, 1.6 ) * p; }
    return sum;
  }`;

function replaceOnce(text, find, replacement) {
  if (text.split(find).length !== 2) throw new Error(`Shader text not found exactly once: ${find}`);
  return text.replace(find, () => replacement);
}

// three.js mixes fog in after tone mapping. Doing it before, in linear light, is what lets the haze match the sky.
(function patchShaders() {
  const chunk = THREE.ShaderChunk;
  chunk.fog_pars_vertex = '#ifdef USE_FOG\n  varying vec3 vAirRay;\n#endif';
  chunk.fog_vertex = '#ifdef USE_FOG\n  vAirRay = ( vec4( mvPosition.xyz, 0.0 ) * viewMatrix ).xyz;\n#endif';
  chunk.fog_pars_fragment = `#ifdef USE_FOG\n  varying vec3 vAirRay;\n  ${AIR_GLSL}\n#endif`;
  chunk.fog_fragment = '';
  chunk.opaque_fragment += '\n#ifdef USE_FOG\n  gl_FragColor.rgb = addHaze( gl_FragColor.rgb, vAirRay );\n#endif\n';
  // SUN_SHADE is how much sunlight reaches this spot; materials that sit under trees define it.
  chunk.lights_fragment_begin = replaceOnce(chunk.lights_fragment_begin, 'getDirectionalLightInfo( directionalLight, directLight );',
    'getDirectionalLightInfo( directionalLight, directLight );\n#ifdef SUN_SHADE\n  directLight.color *= SUN_SHADE;\n#endif');
  // The car takes its ambient light from the reflection map instead of the sky light.
  chunk.lights_fragment_begin = replaceOnce(chunk.lights_fragment_begin, 'irradiance += getHemisphereLightIrradiance( hemisphereLights[ i ], geometryNormal );',
    '#ifndef NO_SKY_LIGHT\n  irradiance += getHemisphereLightIrradiance( hemisphereLights[ i ], geometryNormal );\n#endif');
})();

// Add code to one of three.js's materials. `vertex` and `fragment` list [text to find, code to put after it].
function extend(material, name, { defines = {}, uniforms = {}, vertex = [], fragment = [] }) {
  material.defines = { ...material.defines, ...defines };
  material.onBeforeCompile = shader => {
    Object.assign(shader.uniforms, uniforms);
    for (const [find, code] of vertex) shader.vertexShader = replaceOnce(shader.vertexShader, find, `${find}\n${code}`);
    for (const [find, code] of fragment) shader.fragmentShader = replaceOnce(shader.fragmentShader, find, `${find}\n${code}`);
  };
  material.customProgramCacheKey = () => name;
  return material;
}

const clock = { value: 0 };          // seconds, for anything that moves in the wind
