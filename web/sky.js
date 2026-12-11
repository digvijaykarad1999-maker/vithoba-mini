// VITHOBA · the real sun and moon over the house (Pune, Baner), worked out on the deck itself.
// Low-precision formulas (Paul Schlyter's, with the main lunar perturbations): good to about a quarter of a degree for
// the sun and half a degree for the moon, which is far finer than a pixel of the sky strip. No network, no library.
(function (root) {
  'use strict';
  const HOME = { lat: 18.56, lon: 73.79 };          // Baner, Pune
  const RAD = Math.PI / 180;
  const rev = x => x - Math.floor(x / 360) * 360;
  const sin = d => Math.sin(d * RAD), cos = d => Math.cos(d * RAD);

  function bodies(ms, where) {
    const lat = (where || HOME).lat, lon = (where || HOME).lon;
    const d = ms / 86400000 + 2440587.5 - 2451543.5;               // days since 2000 Jan 0.0 UT
    const ecl = 23.4393 - 3.563e-7 * d;
    // the sun
    const ws = 282.9404 + 4.70935e-5 * d, es = 0.016709 - 1.151e-9 * d, Ms = rev(356.0470 + 0.9856002585 * d);
    const Es = Ms + es / RAD * sin(Ms) * (1 + es * cos(Ms));
    const sx = cos(Es) - es, sy = Math.sqrt(1 - es * es) * sin(Es);
    const lonS = rev(Math.atan2(sy, sx) / RAD + ws);
    // the moon
    const N = rev(125.1228 - 0.0529538083 * d), inc = 5.1454, w = rev(318.0634 + 0.1643573223 * d), e = 0.0549;
    const M = rev(115.3654 + 13.0649929509 * d);
    let E = M + e / RAD * sin(M) * (1 + e * cos(M));
    for (let k = 0; k < 6; k++) E = E - (E - e / RAD * sin(E) - M) / (1 - e * cos(E));
    const mx = cos(E) - e, my = Math.sqrt(1 - e * e) * sin(E);
    const v = Math.atan2(my, mx) / RAD;
    const xe = cos(N) * cos(v + w) - sin(N) * sin(v + w) * cos(inc);
    const ye = sin(N) * cos(v + w) + cos(N) * sin(v + w) * cos(inc);
    const ze = sin(v + w) * sin(inc);
    let lonM = rev(Math.atan2(ye, xe) / RAD), latM = Math.atan2(ze, Math.hypot(xe, ye)) / RAD;
    const Ls = rev(Ms + ws), Lm = rev(M + w + N), D = rev(Lm - Ls), F = rev(Lm - N);
    lonM += -1.274 * sin(M - 2 * D) + 0.658 * sin(2 * D) - 0.186 * sin(Ms) - 0.059 * sin(2 * M - 2 * D)
      - 0.057 * sin(M - 2 * D + Ms) + 0.053 * sin(M + 2 * D) + 0.046 * sin(2 * D - Ms) + 0.041 * sin(M - Ms)
      - 0.035 * sin(D) - 0.031 * sin(M + Ms);
    latM += -0.173 * sin(F - 2 * D) - 0.055 * sin(M - F - 2 * D) - 0.046 * sin(M + F - 2 * D) + 0.033 * sin(F + 2 * D)
      + 0.017 * sin(2 * M + F);
    // from the sky to the house
    const UT = (((ms % 86400000) + 86400000) % 86400000) / 3600000;
    const LST = rev(Ls + 180 + UT * 15 + lon);
    function place(L, B) {
      const x = cos(L) * cos(B), y = sin(L) * cos(B), z = sin(B);
      const yq = y * cos(ecl) - z * sin(ecl), zq = y * sin(ecl) + z * cos(ecl);
      const RA = Math.atan2(yq, x) / RAD, Dec = Math.atan2(zq, Math.hypot(x, yq)) / RAD, HA = LST - RA;
      const xh = cos(HA) * cos(Dec), yh = sin(HA) * cos(Dec), zh = sin(Dec);
      const xr = xh * sin(lat) - zh * cos(lat), zr = xh * cos(lat) + zh * sin(lat);
      return { az: rev(Math.atan2(yh, xr) / RAD + 180), alt: Math.asin(Math.max(-1, Math.min(1, zr))) / RAD };
    }
    const sun = place(lonS, 0), moon = place(lonM, latM);
    moon.alt -= 0.95 * cos(moon.alt);                               // seen from the ground, not the earth's centre
    const elong = rev(lonM - lonS);
    moon.lit = (1 - cos(elong)) / 2;                                // 0 new, 1 full
    moon.waxing = elong < 180;
    moon.age = elong / 360 * 29.53;                                 // days since new moon, roughly
    return { sun, moon };
  }

  // the next time the sun crosses the horizon (rising or setting) after ms, to the minute
  function next(ms, rising, where) {
    let prev = bodies(ms, where).sun.alt + 0.833;
    for (let t = ms + 60000; t < ms + 2 * 86400000; t += 60000 * 2) {
      const a = bodies(t, where).sun.alt + 0.833;
      if (rising ? (prev < 0 && a >= 0) : (prev >= 0 && a < 0)) return t;
      prev = a;
    }
    return null;
  }

  const api = { HOME, bodies, next };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.SKY = api;
})(this);
