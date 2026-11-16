/**
 * Monetary utilities strictly adhering to integer arithmetic.
 * Never multiplies or divides by floating point numbers!
 */

export function formatKurusToTl(kurus: number): string {
  const isNegative = kurus < 0;
  const absKurus = Math.abs(Math.round(kurus));
  const tl = Math.floor(absKurus / 100);
  const cents = absKurus % 100;
  const centsStr = cents.toString().padStart(2, '0');
  const sign = isNegative ? '-' : '';
  return `${sign}${tl},${centsStr} TL`;
}

/**
 * Format kuruş as an input field string (e.g. "12,50" or "-12,50") using pure integer arithmetic.
 * Never multiplies or divides by floating point numbers!
 */
export function formatKurusInput(kurus: number): string {
  const isNegative = kurus < 0;
  const absKurus = Math.abs(Math.round(kurus));
  const tl = Math.floor(absKurus / 100);
  const cents = (absKurus % 100).toString().padStart(2, '0');
  const sign = isNegative ? '-' : '';
  return `${sign}${tl},${cents}`;
}

export function parseTlToKurus(raw: string): number | null {
  if (!raw) return null;
  const trimmed = raw.trim();
  if (!trimmed) return null;

  // Remove optional trailing or leading currency symbols/words
  const cleaned = trimmed.replace(/\bTL\b|\btl\b|₺/g, '').trim();
  if (!cleaned) return null;

  const isNegative = cleaned.startsWith('-');
  const unsigned = isNegative
    ? cleaned.slice(1).trim()
    : cleaned.startsWith('+')
      ? cleaned.slice(1).trim()
      : cleaned;

  // Check for invalid characters (only digits, dot, comma allowed)
  if (!/^[0-9.,]+$/.test(unsigned)) return null;

  // Multiple separators are invalid
  const separatorMatch = unsigned.match(/[.,]/g);
  if (separatorMatch && separatorMatch.length > 1) {
    return null;
  }

  let intPart = unsigned;
  let decPart = '';

  if (separatorMatch && separatorMatch.length === 1) {
    const sep = separatorMatch[0];
    const parts = unsigned.split(sep);
    intPart = parts[0];
    decPart = parts[1];
  }

  if (decPart.length > 2) {
    return null;
  }

  if (intPart === '' && decPart === '') {
    return null;
  }

  const intVal = intPart === '' ? 0 : parseInt(intPart, 10);
  if (isNaN(intVal)) return null;

  const paddedDec = decPart.padEnd(2, '0');
  const decVal = paddedDec === '' ? 0 : parseInt(paddedDec, 10);
  if (isNaN(decVal)) return null;

  const totalKurus = intVal * 100 + decVal;
  return isNegative ? -totalKurus : totalKurus;
}
