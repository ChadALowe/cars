// Only the parts of three.js the game uses. Rebuild three.min.js with:
//   npm install three@0.186.1 esbuild
//   npx esbuild three-entry.js --bundle --minify --format=iife --global-name=THREE --outfile=three.min.js
export {
  REVISION, WebGLRenderer, WebGLRenderTarget, PMREMGenerator, ShaderChunk,
  Scene, Fog, Group, Object3D, Mesh, InstancedMesh, Points, PerspectiveCamera, OrthographicCamera,
  DirectionalLight, HemisphereLight,
  BufferGeometry, BufferAttribute, PlaneGeometry, CylinderGeometry, SphereGeometry,
  MeshBasicMaterial, MeshLambertMaterial, MeshStandardMaterial, MeshPhysicalMaterial, ShaderMaterial,
  CanvasTexture, DataTexture, Texture,
  Color, Vector2, Vector3, Vector4, Quaternion, Matrix4, Euler, Sphere, Box3,
  SRGBColorSpace, LinearSRGBColorSpace, NoColorSpace, NeutralToneMapping, NoToneMapping,
  PCFShadowMap, PCFSoftShadowMap, VSMShadowMap, FrontSide, BackSide, DoubleSide, RepeatWrapping, ClampToEdgeWrapping, MirroredRepeatWrapping,
  LinearFilter, NearestFilter, LinearMipmapLinearFilter, EquirectangularReflectionMapping,
  AdditiveBlending, NormalBlending, DynamicDrawUsage, RedFormat, RGBAFormat, UnsignedByteType, HalfFloatType,
} from 'three';
