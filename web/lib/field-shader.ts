// The field: the poster's grainy iridescent ground, as one fragment shader with dials.
//   day   0 is the night (dark, low colour, the bands still drift), 1 is the full field
//   wipe  a circle (centre and radius in canvas pixels) inside which `wipeDay` replaces `day`
//   paper how far the colour is washed toward the paper (the lyrics glow), 0 for none
//   pull  how much the bands lean toward the cursor
// Coordinates are taken from the window's own origin, so the bands scroll with their section.

export const FIELD_VERT = `attribute vec2 a; void main() { gl_Position = vec4(a, 0.0, 1.0); }`;

export const FIELD_FRAG = `
precision highp float;
uniform vec2 origin;     // window bottom-left in canvas px
uniform vec2 size;       // window size in canvas px
uniform float t;
uniform float seed;
uniform float day;
uniform vec3 wipe;       // cx, cy, radius in canvas px (radius < 0: no wipe)
uniform float wipeDay;
uniform float paper;
uniform vec3 paperRgb;
uniform vec2 mouse;      // cursor in window uv
uniform float pull;
uniform float grain;
uniform float flatTop;
uniform float tint;      // the lyrics glow: a ramp position (1 deep blue at 1 AM, 0.375 warm by 7 AM); < 0 for none      // canvas px from the window's top over which the night starts flat (seam A meets it)

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float noise(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  vec2 u = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(i), hash(i + vec2(1, 0)), u.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), u.x), u.y);
}

// The poster's ramp bounces: blue, green, yellow, orange, red, then back down the same way.
vec3 ramp(float x) {
  vec3 c0 = vec3(0.424, 0.769, 0.957); // --g-blue
  vec3 c1 = vec3(0.557, 0.878, 0.612); // --g-green
  vec3 c2 = vec3(1.000, 0.847, 0.416); // --g-yellow
  vec3 c3 = vec3(1.000, 0.541, 0.290); // --g-orange
  vec3 c4 = vec3(1.000, 0.369, 0.357); // --g-red
  float s = abs(fract(x * 0.5) * 2.0 - 1.0) * 4.0; // 0..4..0
  vec3 c = mix(c0, c1, smoothstep(0.0, 1.0, s));
  c = mix(c, c2, smoothstep(1.0, 2.0, s));
  c = mix(c, c3, smoothstep(2.0, 3.0, s));
  c = mix(c, c4, smoothstep(3.0, 4.0, s));
  return c;
}

vec3 field(vec2 p, float d) {
  float tt = t * 0.045;
  // Broad, slow warps make the long S-shaped bands; a slow noise lets bands swell and thin as they travel.
  vec2 q = p;
  q += 0.55 * vec2(sin(p.y * 0.85 + tt * 1.7 + seed), cos(p.x * 0.7 - tt * 1.3 + seed * 1.7));
  q += 0.35 * (vec2(noise(p * 0.55 + tt), noise(p * 0.55 - tt + 7.3)) - 0.5);
  float swell = noise(q * 0.8 - tt * 0.6) * 0.9;
  float w = dot(q, normalize(vec2(0.5, 1.0))) * 0.95 + 0.45 * sin(q.x * 1.4 - tt * 2.0) + swell + d;
  float x = w + tt * 0.35;
  // Hold each colour for a while before it turns, so bands have bodies, not just edges.
  float s4 = abs(fract(x * 0.5) * 2.0 - 1.0) * 4.0;
  float held = floor(s4) + smoothstep(0.05, 0.95, fract(s4));
  vec3 c = ramp(held / 4.0);
  c = mix(c, vec3(1.0), 0.1);
  // A thin pale sheen only where the ramp turns at its blue end, like light on a film.
  float k = fract(x * 0.5);
  float ridge = exp(-pow(min(k, 1.0 - k) * 40.0, 2.0));
  c = mix(c, vec3(0.92, 0.98, 1.0), ridge * 0.6);
  return c;
}

void main() {
  vec2 px = gl_FragCoord.xy - origin;
  vec2 uv = px / size;
  vec2 p = px / size.y * 1.6 + vec2(seed * 3.1, -seed * 1.3);
  vec2 aspect = vec2(size.x / size.y, 1.0);
  float near = length((uv - mouse) * aspect);
  float d = pull * exp(-near * 2.4) * 0.45;
  vec3 c = field(p, d);

  float dd = day;
  if (wipe.z >= 0.0) {
    float edge = length(gl_FragCoord.xy - wipe.xy) - wipe.z;
    dd = mix(wipeDay, day, smoothstep(-1.5, 1.5, edge));
  }
  // The night: the same bands, almost black and nearly grey, so the dark is never flat.
  float l = dot(c, vec3(0.299, 0.587, 0.114));
  vec3 night = max(mix(vec3(l), c, 0.35) * 0.14 - 0.02, vec3(0.04, 0.043, 0.047));
  c = mix(night, c, dd);
  // At the window's top the night is flat --night, so the falling disc (flat) meets it without a seam;
  // the bands rise out of it further down. Only the night part flattens: morning keeps its colour.
  if (flatTop > 0.0) {
    float fromTop = origin.y + size.y - gl_FragCoord.y;
    c = mix(c, vec3(0.051, 0.055, 0.059), (1.0 - dd) * (1.0 - smoothstep(0.0, flatTop, fromTop)));
  }
  if (tint >= 0.0) {
    // The glow: one colour of the ramp, chosen by the time of the line being played, moving gently, in a soft
    // band across the middle of the window; the paper covers the rest.
    c = mix(ramp(tint + (c.r - c.b) * 0.08), c, 0.25);
    float band = exp(-pow((uv.y - 0.5) / 0.34, 2.0));
    c = mix(paperRgb, c, (1.0 - paper) * band);
  } else {
    c = mix(c, paperRgb, paper);
  }

  float g = hash(gl_FragCoord.xy + fract(t * 7.0) * 91.0) - 0.5;
  c += g * grain * mix(0.35, 1.0, dd);
  gl_FragColor = vec4(c, 1.0);
}`;
