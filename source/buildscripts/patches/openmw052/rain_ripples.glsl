#ifndef LIB_WATER_RIPPLES
#define LIB_WATER_RIPPLES

// OPENMW_ANDROID_052_CHEAPER_WATER
const float RAIN_RIPPLE_GAPS = 10.0;
const float RAIN_RIPPLE_RADIUS = 0.2;

// Products instead of pow() with the exponents 4.0, 3.5 and 3.0.
vec2 randOffset(vec2 c, float time)
{
  time = fract(time/1000.0);
  c = vec2(c.x * c.y /  8.0 + c.y * 0.3 + c.x * 0.2,
           c.x * c.y / 14.0 + c.y * 0.5 + c.x * 0.7);
  vec2 x = fract(time + c/1000.0)*3.0+1.0;
  x = fract(x*x*x * vec2(x.x, sqrt(x.y)))*3.0+1.0;
  return fract(c * (fract(x*x*x) + 1.0));
}

float randPhase(vec2 c)
{
  return fract((c.x * c.y) /  (c.x + c.y + 0.1));
}

vec2 blip(vec2 x)
{
  x = max(vec2(0.0), 1.0-x*x);
  return x*x*x;
}

vec2 blipDerivative(vec2 x)
{
  vec2 n = x*x-1.0;
  return -6.0*x*n*n;
}

const float RAIN_RING_TIME_OFFSET = 1.0/6.0;

#if @rainRippleDetail > 0
const float RAIN_RING_COUNT = 4.0;
#else
const float RAIN_RING_COUNT = 1.0;
#endif

// Rings of the drop that fell into this grid cell in the given period; age is the time since then in periods.
vec4 circles(vec2 coords, vec2 corner, float period, float age)
{
  vec2 center = vec2(0.5,0.5) + (0.5 - RAIN_RIPPLE_RADIUS) * (2.0 * randOffset(corner, period) - 1.0);
  vec2 toCenter = coords - center;
  float d = length(toCenter);
  float ringsPassed = (age-d/RAIN_RIPPLE_RADIUS)/RAIN_RING_TIME_OFFSET;
  if (d >= RAIN_RIPPLE_RADIUS || ringsPassed <= 0.0 || ringsPassed >= RAIN_RING_COUNT + 1.0)
    return vec4(0.0);

#if @rainRippleDetail > 0
// normal mapped ripples
  // A ring is two offsets wide, so two of them cover this pixel, the newer one in x.
  vec2 ring = floor(ringsPassed) - vec2(0.0, 1.0);
  vec2 ringfollower = ringsPassed - ring - 1.0; // -1.0 ~ +1.0 cover the breadth of the ripple's ring
  vec2 energy = clamp(1.0 - age + ring*RAIN_RING_TIME_OFFSET, 0.0, 1.0)
    * step(0.0, ring) * step(ring, vec2(RAIN_RING_COUNT - 1.0));
  vec2 height = blip(ringfollower*2.0+0.5)*energy*energy; // brighten up outer edge of ring; for fake specularity
  vec2 range_limit = vec2(blip(ringfollower).x, 1.0);
  // The normal of a ring is normalize(vec3(toCenter*slope, 0.5)), each ring has half the weight of the one before.
  vec2 slope = -5.0*blipDerivative(ringfollower)*energy*energy;
  vec2 strength = inversesqrt(d*d*slope*slope + 0.25)*energy*range_limit*exp2(-ring);

  vec4 ret;
  ret.xy = toCenter * dot(slope*strength, 1.0 - 2.0*mod(ring, 2.0));
  // z should always point up
  ret.z  = 0.5 * dot(strength, range_limit);
  // fake specularity looks weird if we use every single ring, also if the inner rings are too bright
  ret.w  = dot(height, vec2(equal(ring, vec2(0.0))) + vec2(equal(ring, vec2(2.0)))/8.0)*1.5;
  return ret;
#else
// ring-only ripples
  float energy = 1.0-age;
  return vec4(0.0, 0.0, 0.0, blip(vec2(ringsPassed*2.0-1.5)).x*energy*energy*1.5); // fake specularity
#endif
}

vec4 rain(vec2 uv, float time)
{
  uv *= RAIN_RIPPLE_GAPS;
  vec2 f_part = fract(uv);
  vec2 i_part = floor(uv);
  float adjusted_time = time * 1.2 + randPhase(i_part);
  float period = floor(adjusted_time);
  float age = adjusted_time - period;
  vec4 ret = circles(f_part, i_part, period, age);
#if @rainRippleDetail > 0
  // The later rings of the previous drop end in the first half of the period.
  if (age < (RAIN_RING_COUNT - 1.0)*RAIN_RING_TIME_OFFSET)
    ret += circles(f_part, i_part, period - 1.0, age + 1.0);
#endif
  return ret;
}

vec2 complex_mult(vec2 a, vec2 b)
{
    return vec2(a.x*b.x - a.y*b.y, a.x*b.y + a.y*b.x);
}
vec4 rainCombined(vec2 uv, float time) // returns ripple normal in xyz and fake specularity in w
{
#if @rainRippleDetail == 2
  const int layers = 5;
#else
  const int layers = 2;
#endif
  // A loop on purpose: written out, the layers make the water shader so long that two cost as much as five.
  vec4 ret = vec4(0.0);
  for (int i = 0; i < layers; ++i)
  {
    vec2 p = uv;
    if (i == 1)
      p = complex_mult(uv, vec2(0.4, 0.7)) + vec2(1.2, 3.0);
    else if (i == 2)
      p = uv * 0.75 + vec2( 3.7,18.9);
    else if (i == 3)
      p = uv * 0.9  + vec2( 5.7,30.1);
    else if (i == 4)
      p = uv * 1.0  + vec2(10.5 ,5.7);
    ret += rain(p, time);
  }
  return ret;
}

#endif
