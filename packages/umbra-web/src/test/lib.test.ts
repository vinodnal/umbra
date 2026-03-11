import { describe, it, expect } from 'vitest';
import { formatBytes, formatDuration } from '@/lib/utils';
import { APP_VERSION, BYTES_PER_KB, GITHUB_REPO_URL } from '@/lib/constants';

describe('formatBytes', () => {
  it('formats zero bytes', () => {
    expect(formatBytes(0)).toBe('0 B');
  });

  it('formats bytes below 1 KB', () => {
    expect(formatBytes(512)).toBe('512 B');
  });

  it('formats kilobytes', () => {
    expect(formatBytes(BYTES_PER_KB)).toBe('1.0 KB');
  });

  it('formats kilobytes with decimal', () => {
    expect(formatBytes(1.5 * BYTES_PER_KB)).toBe('1.5 KB');
  });

  it('formats megabytes', () => {
    expect(formatBytes(1.5 * BYTES_PER_KB * BYTES_PER_KB)).toBe('1.5 MB');
  });

  it('formats gigabytes', () => {
    expect(formatBytes(2.3 * BYTES_PER_KB ** 3)).toBe('2.3 GB');
  });
});

describe('formatDuration', () => {
  it('returns "—" for null', () => {
    expect(formatDuration(null)).toBe('—');
  });

  it('returns "—" for undefined', () => {
    expect(formatDuration(undefined)).toBe('—');
  });

  it('formats seconds only', () => {
    expect(formatDuration(45)).toBe('45s');
  });

  it('formats minutes and seconds', () => {
    expect(formatDuration(125)).toBe('2m 5s');
  });

  it('formats hours, minutes, seconds', () => {
    expect(formatDuration(3661)).toBe('1h 1m 1s');
  });
});

describe('constants', () => {
  it('APP_VERSION is semver-shaped', () => {
    expect(APP_VERSION).toMatch(/^\d+\.\d+\.\d+/);
  });

  it('GITHUB_REPO_URL points to vinodnal/umbra', () => {
    expect(GITHUB_REPO_URL).toContain('vinodnal/umbra');
  });
});
