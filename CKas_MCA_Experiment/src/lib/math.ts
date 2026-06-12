export type FilterParams = {
  scale: number;
  damping: number;
  frequency: number; // omega_n
};

export type Complex = { r: number; i: number };

export function addC(a: Complex, b: Complex): Complex {
  return { r: a.r + b.r, i: a.i + b.i };
}

export function magC(a: Complex): number {
  return Math.sqrt(a.r * a.r + a.i * a.i);
}

export function phaseC(a: Complex): number {
  return Math.atan2(a.i, a.r) * (180 / Math.PI); // Return in degrees
}

// Compute H_HP(jw)
export function getHighPassComplex(w: number, p: FilterParams): Complex {
  const { scale: K, damping: z, frequency: wn } = p;
  // Numerator: -K * w^2 + j*0
  const numR = -K * w * w;
  const numI = 0;
  
  // Denominator: (wn^2 - w^2) + j(2*z*wn*w)
  const denR = wn * wn - w * w;
  const denI = 2 * z * wn * w;
  
  // (numR + j numI) / (denR + j denI)
  const denMag2 = denR * denR + denI * denI;
  if (denMag2 === 0) return { r: 0, i: 0 };
  
  return {
    r: (numR * denR + numI * denI) / denMag2,
    i: (numI * denR - numR * denI) / denMag2,
  };
}

// Compute H_LP(jw)
export function getLowPassComplex(w: number, p: FilterParams): Complex {
  const { scale: K, damping: z, frequency: wn } = p;
  // Numerator: K * wn^2 + j*0
  const numR = K * wn * wn;
  const numI = 0;
  
  // Denominator: (wn^2 - w^2) + j(2*z*wn*w)
  const denR = wn * wn - w * w;
  const denI = 2 * z * wn * w;
  
  const denMag2 = denR * denR + denI * denI;
  if (denMag2 === 0) return { r: 0, i: 0 };
  
  return {
    r: (numR * denR + numI * denI) / denMag2,
    i: (numI * denR - numR * denI) / denMag2,
  };
}

// Calculate Step Response for High-pass
export function stepResponseHP(t: number, p: FilterParams): number {
  const { scale: K, damping: z, frequency: wn } = p;
  if (wn === 0) return 0;

  if (z < 1) {
    const wd = wn * Math.sqrt(1 - z * z);
    return K * Math.exp(-z * wn * t) * (Math.cos(wd * t) - (z / Math.sqrt(1 - z * z)) * Math.sin(wd * t));
  } else if (z === 1) {
    return K * Math.exp(-wn * t) * (1 - wn * t);
  } else {
    const p1 = wn * (-z + Math.sqrt(z * z - 1));
    const p2 = wn * (-z - Math.sqrt(z * z - 1));
    if (p1 === p2) return K * Math.exp(p1 * t); // Safety fallback
    return K * (p1 * Math.exp(p1 * t) - p2 * Math.exp(p2 * t)) / (p1 - p2);
  }
}

// Calculate Step Response for Low-pass
export function stepResponseLP(t: number, p: FilterParams): number {
  const { scale: K, damping: z, frequency: wn } = p;
  if (wn === 0) return K;

  if (z < 1) {
    const wd = wn * Math.sqrt(1 - z * z);
    return K * (1 - Math.exp(-z * wn * t) * (Math.cos(wd * t) + (z / Math.sqrt(1 - z * z)) * Math.sin(wd * t)));
  } else if (z === 1) {
    return K * (1 - Math.exp(-wn * t) * (1 + wn * t));
  } else {
    const p1 = wn * (-z + Math.sqrt(z * z - 1));
    const p2 = wn * (-z - Math.sqrt(z * z - 1));
    if (p1 === p2) return K * (1 - Math.exp(p1 * t)); // Safety fallback
    return K * (1 + (p2 * Math.exp(p1 * t) - p1 * Math.exp(p2 * t)) / (p1 - p2));
  }
}

export function normalizePhase(phase: number): number {
  // Keep phase within -180 to 180 degrees
  let p = phase % 360;
  if (p > 180) p -= 360;
  if (p < -180) p += 360;
  return p;
}
