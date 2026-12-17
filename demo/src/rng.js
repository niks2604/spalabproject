// ---- Bit-exact ports of the numpy / pandas random generators simulate.py uses ----
// numpy Generator(PCG64) seeded through SeedSequence; legacy RandomState (MT19937) for pandas sample().
const M64 = (1n << 64n) - 1n, M128 = (1n << 128n) - 1n;
const PCG_MULT = (2549297995355413924n << 64n) | 4865540595714422341n;

function seedSequenceState(seed, n) {          // numpy.random.SeedSequence(seed).generate_state(n, uint64)
  const M32 = 0xFFFFFFFF;
  const mul = (a, b) => Number((BigInt(a) * BigInt(b)) & 0xFFFFFFFFn);
  let hashConst = 0x43b0d7e5;
  const hashmix = (v) => {
    v = (v ^ hashConst) >>> 0; hashConst = mul(hashConst, 0x931e8875);
    v = mul(v, hashConst); v = (v ^ (v >>> 16)) >>> 0; return v;
  };
  const mix = (x, y) => {
    let r = (mul(0xca01f9dd, x) - mul(0x4973f715, y)) >>> 0;
    return (r ^ (r >>> 16)) >>> 0;
  };
  const entropy = [Number(BigInt(seed) & 0xFFFFFFFFn)]; // seeds < 2^32 only
  const pool = [0, 0, 0, 0];
  for (let i = 0; i < 4; i++) pool[i] = hashmix(i < entropy.length ? entropy[i] : 0);
  for (let i = 0; i < 4; i++) for (let j = 0; j < 4; j++) if (i !== j) pool[j] = mix(pool[j], hashmix(pool[i]));
  hashConst = 0x8b51f9dd;
  const out32 = [];
  for (let i = 0; i < 2 * n; i++) {
    let d = pool[i % 4] ^ hashConst; hashConst = mul(hashConst, 0x58f38ded);
    d = mul(d, hashConst); d = (d ^ (d >>> 16)) >>> 0; out32.push(d);
  }
  const out = [];
  for (let i = 0; i < n; i++) out.push((BigInt(out32[2 * i + 1]) << 32n) | BigInt(out32[2 * i]));
  return out;
}

class PCG64 {                                   // numpy default_rng(seed)
  constructor(seed) {
    const [a, b, c, d] = seedSequenceState(seed, 4);
    const initstate = (a << 64n) | b, initseq = (c << 64n) | d;
    this.inc = ((initseq << 1n) | 1n) & M128;
    this.state = 0n; this._step();
    this.state = (this.state + initstate) & M128; this._step();
  }
  _step() { this.state = (this.state * PCG_MULT + this.inc) & M128; }
  next64() {
    this._step();
    const hi = this.state >> 64n, lo = this.state & M64, x = hi ^ lo, rot = this.state >> 122n;
    return ((x >> rot) | (x << ((64n - rot) & 63n))) & M64;
  }
  random() { return Number(this.next64() >> 11n) * (1 / 9007199254740992); }   // [0,1), 53 bits
  // numpy pcg64_next32: one 64-bit draw serves two 32-bit requests (low half first, then the buffered high half)
  next32() {
    if (this._has32) { this._has32 = false; return this._u32; }
    const v = this.next64(); this._has32 = true; this._u32 = Number(v >> 32n);
    return Number(v & 0xFFFFFFFFn);
  }
  // Generator.integers(0, high) for high <= 2^32 (numpy: buffered 32-bit Lemire rejection)
  integers(high) {
    const rng = high - 1; if (rng === 0) return 0;
    const range = BigInt(rng) + 1n;
    let m = BigInt(this.next32()) * range, left = Number(m & 0xFFFFFFFFn);
    if (left < Number(range)) {
      const thr = Number((0x100000000n - range) % range);
      while (left < thr) { m = BigInt(this.next32()) * range; left = Number(m & 0xFFFFFFFFn); }
    }
    return Number(m >> 32n);
  }
  // Generator.choice(n, size, p): inverse-CDF with right-side search on uniform draws
  choiceP(size, p) {
    const cdf = new Float64Array(p.length); let s = 0;
    for (let i = 0; i < p.length; i++) { s += p[i]; cdf[i] = s; }
    for (let i = 0; i < p.length; i++) cdf[i] /= cdf[p.length - 1];
    const u = new Float64Array(size); for (let i = 0; i < size; i++) u[i] = this.random();
    const out = new Int32Array(size);
    for (let i = 0; i < size; i++) {
      let lo = 0, hi = p.length;                // first index with cdf > u  (side='right')
      while (lo < hi) { const mid = (lo + hi) >> 1; if (cdf[mid] <= u[i]) lo = mid + 1; else hi = mid; }
      out[i] = lo;
    }
    return out;
  }
}

class MT19937 {                                 // numpy.random.RandomState(seed)
  constructor(seed) {
    this.mt = new Uint32Array(624); this.mt[0] = seed >>> 0;
    for (let i = 1; i < 624; i++) {
      const prev = this.mt[i - 1] ^ (this.mt[i - 1] >>> 30);
      this.mt[i] = (Math.imul(1812433253, prev) + i) >>> 0;
    }
    this.idx = 624;
  }
  next32() {
    const mt = this.mt;
    if (this.idx >= 624) {
      for (let k = 0; k < 624; k++) {
        const y = (mt[k] & 0x80000000) | (mt[(k + 1) % 624] & 0x7fffffff);
        mt[k] = mt[(k + 397) % 624] ^ (y >>> 1) ^ ((y & 1) ? 0x9908b0df : 0);
      }
      this.idx = 0;
    }
    let y = mt[this.idx++];
    y ^= y >>> 11; y ^= (y << 7) & 0x9d2c5680; y ^= (y << 15) & 0xefc60000; y ^= y >>> 18;
    return y >>> 0;
  }
  // RandomState.randint(0, high, size) for high <= 2^32: masked rejection on 32-bit draws
  randint(high, size) {
    const rng = high - 1, out = new Int32Array(size);
    if (rng === 0) return out;
    let mask = rng; mask |= mask >>> 1; mask |= mask >>> 2; mask |= mask >>> 4; mask |= mask >>> 8; mask |= mask >>> 16;
    for (let i = 0; i < size; i++) { let v; do { v = (this.next32() & mask) >>> 0; } while (v > rng); out[i] = v; }
    return out;
  }
}

// numpy aheapsort_ on tosort[pl .. pl+n-1] (1-based indexing, as in numpy), used when introsort recursion is too deep
function heapsortRange(v, tosort, pl, n) {
  const A = (k) => pl + k - 1;                       // a[k] = tosort[pl + k - 1]
  let i, j, tmp;
  for (let l = n >> 1; l > 0; --l) {
    tmp = tosort[A(l)];
    for (i = l, j = l << 1; j <= n;) {
      if (j < n && v[tosort[A(j)]] < v[tosort[A(j + 1)]]) j += 1;
      if (v[tmp] < v[tosort[A(j)]]) { tosort[A(i)] = tosort[A(j)]; i = j; j += j; } else break;
    }
    tosort[A(i)] = tmp;
  }
  for (; n > 1;) {
    tmp = tosort[A(n)]; tosort[A(n)] = tosort[A(1)]; n -= 1;
    for (i = 1, j = 2; j <= n;) {
      if (j < n && v[tosort[A(j)]] < v[tosort[A(j + 1)]]) j++;
      if (v[tmp] < v[tosort[A(j)]]) { tosort[A(i)] = tosort[A(j)]; i = j; j += j; } else break;
    }
    tosort[A(i)] = tmp;
  }
}

// numpy's classic introsort argsort (npy_aquicksort), so tied timestamps order exactly as pandas sort_values()
function numpyArgsort(v) {
  const num = v.length, tosort = Int32Array.from({ length: num }, (_, i) => i);
  const SMALL = 15, stack = [], depthStack = [];
  let pl = 0, pr = num - 1, cdepth = (31 - Math.clz32(Math.max(num, 1))) * 2;
  const swap = (a, b) => { const t = tosort[a]; tosort[a] = tosort[b]; tosort[b] = t; };
  for (;;) {
    let popped = false;
    if (cdepth < 0) { heapsortRange(v, tosort, pl, pr - pl + 1); popped = true; }
    while (!popped && pr - pl > SMALL) {
      const pm = pl + ((pr - pl) >> 1);
      if (v[tosort[pm]] < v[tosort[pl]]) swap(pm, pl);
      if (v[tosort[pr]] < v[tosort[pm]]) swap(pr, pm);
      if (v[tosort[pm]] < v[tosort[pl]]) swap(pm, pl);
      const vp = v[tosort[pm]];
      let pi = pl, pj = pr - 1;
      swap(pm, pj);
      for (;;) {
        do { ++pi; } while (v[tosort[pi]] < vp);
        do { --pj; } while (vp < v[tosort[pj]]);
        if (pi >= pj) break;
        swap(pi, pj);
      }
      swap(pi, pr - 1);
      if (pi - pl < pr - pi) { stack.push(pi + 1, pr); pr = pi - 1; }
      else { stack.push(pl, pi - 1); pl = pi + 1; }
      depthStack.push(--cdepth);
    }
    if (!popped) for (let pi = pl + 1; pi <= pr; ++pi) {
      const vi = tosort[pi], vp = v[vi]; let pj = pi, pk = pi - 1;
      while (pj > pl && vp < v[tosort[pk]]) { tosort[pj--] = tosort[pk--]; }
      tosort[pj] = vi;
    }
    if (stack.length === 0) break;
    pr = stack.pop(); pl = stack.pop(); cdepth = depthStack.pop();
  }
  return tosort;
}
