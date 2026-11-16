import { describe, it, expect } from 'vitest';
import { formatKurusInput, formatKurusToTl, parseTlToKurus } from '../utils/money';

describe('formatKurusToTl', () => {
  it('formats positive kurus to Turkish Lira with comma decimal', () => {
    expect(formatKurusToTl(96000)).toBe('960,00 TL');
    expect(formatKurusToTl(5)).toBe('0,05 TL');
    expect(formatKurusToTl(0)).toBe('0,00 TL');
  });

  it('formats negative kurus to Turkish Lira cleanly', () => {
    expect(formatKurusToTl(-15050)).toBe('-150,50 TL');
    expect(formatKurusToTl(-5)).toBe('-0,05 TL');
  });
});

describe('formatKurusInput', () => {
  it('formats positive kurus to input field string with comma decimal and no unit', () => {
    expect(formatKurusInput(96000)).toBe('960,00');
    expect(formatKurusInput(1050)).toBe('10,50');
    expect(formatKurusInput(5)).toBe('0,05');
    expect(formatKurusInput(0)).toBe('0,00');
  });

  it('formats negative kurus with leading minus sign', () => {
    expect(formatKurusInput(-15050)).toBe('-150,50');
    expect(formatKurusInput(-5)).toBe('-0,05');
  });
});

describe('parseTlToKurus', () => {
  it('parses valid Turkish Lira strings without float errors', () => {
    expect(parseTlToKurus('960,00')).toBe(96000);
    expect(parseTlToKurus('960.00')).toBe(96000);
    expect(parseTlToKurus('960')).toBe(96000);
    expect(parseTlToKurus('150,50')).toBe(15050);
    expect(parseTlToKurus('0,05')).toBe(5);
    expect(parseTlToKurus('0.5')).toBe(50);
  });

  it('returns null for empty or invalid strings', () => {
    expect(parseTlToKurus('')).toBeNull();
    expect(parseTlToKurus('   ')).toBeNull();
    expect(parseTlToKurus('invalid')).toBeNull();
    expect(parseTlToKurus('12.34.56')).toBeNull();
  });
});
