// The sky: a gradient that agrees with the haze, a sun, and clouds painted once into a texture.
const SKY_GLSL = `
  ${NOISE_GLSL}
  ${AIR_GLSL}
  uniform sampler2D clouds;
  vec3 skyColor( vec3 ray ) {
    float up = max( ray.y, 0.0 );
    vec3 color = mix( hazeColor( ray ), ${glslColor(GAME.sky.middle)}, 1.0 - exp( - up * ${glslNumber(GAME.sky.middleRise)} ) );
    color = mix( color, ${glslColor(GAME.sky.top)}, 1.0 - exp( - up * up * ${glslNumber(GAME.sky.topRise)} ) );
    float towards = max( dot( ray, SUN_DIR ), 0.0 );
    color += ${glslColor(GAME.sky.glow)} * ( pow( towards, 7.0 ) * ${glslNumber(GAME.sky.glowWide)} + pow( towards, 90.0 ) * ${glslNumber(GAME.sky.glowNear)} );
    vec4 cloud = texture2D( clouds, vec2( atan( ray.x, ray.z ) / 6.2831853 + 0.5, asin( up ) / 1.5707963 ) );
    vec3 lit = mix( ${glslColor(GAME.sky.cloudShade)}, ${glslColor(GAME.sky.cloudLight)}, cloud.g );
    lit += ${glslColor(GAME.sky.glow)} * pow( towards, 6.0 ) * ${glslNumber(GAME.sky.cloudGlow)};
    return mix( color, lit, cloud.r );
  }`;

function bakeClouds(renderer) {
  const [width, height] = GAME.sky.cloudSize;
  const material = new THREE.ShaderMaterial({
    vertexShader: 'varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4( position.xy, 0.0, 1.0 ); }',
    fragmentShader: `
      varying vec2 vUv;
      ${NOISE_GLSL}
      const vec2 SUN_WAY = ${`vec2( ${SUN.x.toFixed(5)}, ${SUN.z.toFixed(5)} )`};
      float cover( vec2 p ) {
        vec2 bend = vec2( fbm( p * 0.7 + 3.1 ), fbm( p * 0.7 + 11.7 ) ) - 0.5;
        float big = fbm( p + bend * 1.3 );
        return smoothstep( ${glslNumber(GAME.sky.cloudFrom)}, ${glslNumber(GAME.sky.cloudTo)}, big + ( fbm( p * 4.0 + bend * 3.0 ) - 0.5 ) * 0.16 );
      }
      void main() {
        float around = ( vUv.x - 0.5 ) * 6.2831853, rise = vUv.y * 1.5707963;
        vec3 ray = vec3( sin( around ) * cos( rise ), sin( rise ), cos( around ) * cos( rise ) );
        vec2 p = ray.xz / ( ray.y + 0.13 ) * ${glslNumber(GAME.sky.cloudScale)};
        float here = cover( p ), sunward = cover( p + SUN_WAY * 0.16 );
        float light = clamp( 0.62 + ( here - sunward ) * 0.9 - here * 0.18, 0.0, 1.0 );
        float amount = here * ${glslNumber(GAME.sky.cloudAmount)} * smoothstep( 0.015, 0.16, ray.y );
        gl_FragColor = vec4( amount, light, 0.0, 1.0 );
      }`,
    depthTest: false, depthWrite: false,
  });
  const target = new THREE.WebGLRenderTarget(width, height, { depthBuffer: false, wrapS: THREE.RepeatWrapping });
  paintTexture(renderer, material, target);
  return target.texture;
}

// Run a shader once over a whole texture.
function paintTexture(renderer, material, target) {
  const scene = new THREE.Scene(), quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), material);
  quad.frustumCulled = false;
  scene.add(quad);
  renderer.setRenderTarget(target);
  renderer.render(scene, new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1));
  renderer.setRenderTarget(null);
  quad.geometry.dispose();
  material.dispose();
}

function makeSky(renderer) {
  const clouds = { value: bakeClouds(renderer) };
  const vertexShader = 'varying vec3 vRay; void main() { vRay = position; gl_Position = ( projectionMatrix * vec4( mat3( viewMatrix ) * position, 1.0 ) ).xyww; }';
  const dome = new THREE.Mesh(new THREE.SphereGeometry(1, 48, 24), new THREE.ShaderMaterial({
    vertexShader, uniforms: { clouds }, side: THREE.BackSide, depthWrite: false, fog: false,
    fragmentShader: `
      varying vec3 vRay;
      ${SKY_GLSL}
      void main() {
        vec3 ray = normalize( vRay );
        vec3 color = skyColor( ray );
        color += ${glslColor(GAME.sky.glow)} * smoothstep( ${Math.cos(rad(GAME.sky.sunSize * 1.35))}, ${Math.cos(rad(GAME.sky.sunSize))}, dot( ray, SUN_DIR ) ) * ${glslNumber(GAME.sky.sunBrightness)};
        gl_FragColor = vec4( color, 1.0 );
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
        gl_FragColor.rgb += ( hash( gl_FragCoord.xy ) - 0.5 ) / 255.0;
      }`,
  }));
  dome.frustumCulled = false;
  dome.renderOrder = 5;             // after the solid things, so hidden sky costs nothing

  // What the paint reflects: the same sky over a dark tree line and the ground.
  const around = new THREE.Mesh(new THREE.SphereGeometry(10, 64, 32), new THREE.ShaderMaterial({
    vertexShader: 'varying vec3 vRay; void main() { vRay = position; gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 ); }',
    uniforms: { clouds }, side: THREE.BackSide, depthWrite: false,
    fragmentShader: `
      varying vec3 vRay;
      ${SKY_GLSL}
      void main() {
        vec3 ray = normalize( vRay );
        float way = atan( ray.x, ray.z );
        vec2 ring = vec2( cos( way ), sin( way ) );
        float ridge = ${glslNumber(GAME.reflections.treeHeight)} * ( 0.35 + 0.9 * noise( ring * 5.0 + 20.0 ) + 0.5 * noise( ring * 23.0 + 50.0 ) );
        vec3 color = skyColor( ray );
        color = mix( ${glslColor(GAME.reflections.trees)}, color, smoothstep( ridge - 0.012, ridge + 0.012, ray.y ) );
        vec3 ground = mix( ${glslColor(GAME.reflections.grass)}, ${glslColor(GAME.reflections.road)}, smoothstep( 0.1, 0.42, - ray.y ) );
        color = mix( ground, color, smoothstep( -0.02, 0.005, ray.y ) );
        color = mix( color, vec3( dot( color, vec3( 0.2126, 0.7152, 0.0722 ) ) ), ${glslNumber(GAME.reflections.mute)} );
        gl_FragColor = vec4( color, 1.0 );
      }`,
  }));
  const surroundings = new THREE.Scene();
  surroundings.add(around);
  const generator = new THREE.PMREMGenerator(renderer);
  const reflections = generator.fromScene(surroundings, 0, 0.1, 100, { size: GAME.reflections.size }).texture;
  generator.dispose();
  around.geometry.dispose();
  around.material.dispose();
  return { dome, reflections };
}
