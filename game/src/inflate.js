// Undoes the deflate packing of build.py. Written out here because the browser's own way of doing it makes everything wait its turn, and older phones lack it.
const inflate = (() => {
  const LENGTH = [3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258];
  const LENGTH_MORE = [0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0];
  const BACK = [1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577];
  const BACK_MORE = [0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13];
  const ORDER = [16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15], LONGEST = 15;

  // For every possible next 15 bits: the symbol they start with (times 16) and how many bits it takes.
  function table(lengths) {
    const out = new Uint16Array(1 << LONGEST);
    let code = 0;
    for (let bits = 1; bits <= LONGEST; bits++, code <<= 1) for (let symbol = 0; symbol < lengths.length; symbol++) if (lengths[symbol] === bits) {
      let turned = 0;
      for (let i = 0; i < bits; i++) if (code >> i & 1) turned |= 1 << (bits - 1 - i);
      for (let i = turned; i < out.length; i += 1 << bits) out[i] = symbol << 4 | bits;
      code++;
    }
    return out;
  }

  let plain;                                                // the tables that the format itself lays down
  return (from, size) => {
    const out = new Uint8Array(size);
    let at = 0, to = 0, held = 0, count = 0;
    const need = n => { while (count < n) { held |= (from[at++] || 0) << count; count += 8; } };
    const take = n => { need(n); const v = held & (1 << n) - 1; held >>>= n; count -= n; return v; };
    const next = codes => {
      need(LONGEST);
      const found = codes[held & (1 << LONGEST) - 1], bits = found & 15;
      if (!bits) throw new Error('A model in this page is damaged');
      held >>>= bits; count -= bits;
      return found >> 4;
    };
    for (let last = 0; !last;) {
      last = take(1);
      const kind = take(2);
      if (kind === 0) {
        take(count & 7);
        const n = take(8) | take(8) << 8; take(8); take(8);
        for (let i = 0; i < n; i++) out[to++] = take(8);
        continue;
      }
      let codes, backs;
      if (kind === 1) [codes, backs] = plain = plain || [table([...Array(288).keys()].map(i => i < 144 ? 8 : i < 256 ? 9 : i < 280 ? 7 : 8)), table(Array(30).fill(5))];
      else {
        const many = take(5) + 257, far = take(5) + 1, few = take(4) + 4, first = Array(19).fill(0), lengths = [];
        for (let i = 0; i < few; i++) first[ORDER[i]] = take(3);
        const short = table(first);
        while (lengths.length < many + far) {
          const symbol = next(short);
          if (symbol < 16) lengths.push(symbol);
          else for (let value = symbol === 16 ? lengths[lengths.length - 1] : 0, n = symbol === 16 ? 3 + take(2) : symbol === 17 ? 3 + take(3) : 11 + take(7); n; n--) lengths.push(value);
        }
        codes = table(lengths.slice(0, many)); backs = table(lengths.slice(many));
      }
      for (let symbol; (symbol = next(codes)) !== 256;) {
        if (symbol < 256) { out[to++] = symbol; continue; }
        const n = LENGTH[symbol - 257] + take(LENGTH_MORE[symbol - 257]), b = next(backs), back = BACK[b] + take(BACK_MORE[b]);
        for (let i = 0; i < n; i++, to++) out[to] = out[to - back];
      }
    }
    if (to !== size) throw new Error('A model in this page is damaged');
    return out;
  };
})();
