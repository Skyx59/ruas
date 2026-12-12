import { passwordStrength, validateCredentials, validateDisplayName, validateNote, validatePasswordChange, validateReason, validateReport, validateRunInput, validateTrip } from '../utils/validation';
import { describeWeather, formatDistance, formatDuration, formatPace, formatRupiah, formatStamp, formatTime } from '../utils/format';

describe('validasi akun', () => {
  test('login memerlukan email valid dan password', () => {
    expect(validateCredentials({ email: '', password: '' })).toEqual({ email: 'Email wajib diisi.', password: 'Password wajib diisi.' });
    expect(validateCredentials({ email: 'bukan-email', password: 'x' }).email).toBe('Masukkan alamat email yang valid.');
    expect(validateCredentials({ email: 'a@b.id', password: 'x' })).toEqual({});
  });

  test('registrasi: password 12 sampai 128 karakter, konfirmasi sama, panduan disetujui', () => {
    const base = { displayName: 'Rina', email: 'a@b.id', password: 'pendek', confirmPassword: 'pendek', acceptedGuide: true };
    expect(validateCredentials({ ...base, displayName: '  ' }, true).displayName).toBe('Nama akun wajib diisi.');
    expect(validateCredentials(base, true).password).toBe('Password minimal 12 karakter.');
    expect(validateCredentials({ ...base, password: 'x'.repeat(129), confirmPassword: 'x'.repeat(129) }, true).password).toBe('Password maksimal 128 karakter.');
    expect(validateCredentials({ ...base, password: 'cukup-panjang-1', confirmPassword: 'beda' }, true).confirmPassword).toBe('Konfirmasi password harus sama.');
    expect(validateCredentials({ ...base, password: 'cukup-panjang-1', confirmPassword: 'cukup-panjang-1', acceptedGuide: false }, true).acceptedGuide).toBeDefined();
    expect(validateCredentials({ ...base, password: 'cukup-panjang-1', confirmPassword: 'cukup-panjang-1' }, true)).toEqual({});
  });

  test('nama akun 1 sampai 50 karakter', () => {
    expect(validateDisplayName('Rezky')).toBeNull();
    expect(validateDisplayName('')).toBe('Nama akun wajib diisi.');
    expect(validateDisplayName('x'.repeat(51))).toContain('50');
  });

  test('ganti password: baru minimal 12, berbeda, dan dikonfirmasi', () => {
    expect(validatePasswordChange({ currentPassword: 'lama-yang-panjang', newPassword: 'baru-yang-panjang', confirmPassword: 'baru-yang-panjang' })).toEqual({});
    expect(validatePasswordChange({ currentPassword: '', newPassword: 'pendek', confirmPassword: 'x' })).toEqual({
      currentPassword: 'Password saat ini wajib diisi.', newPassword: 'Password baru minimal 12 karakter.', confirmPassword: 'Konfirmasi password harus sama.',
    });
    expect(validatePasswordChange({ currentPassword: 'sama-persis-12', newPassword: 'sama-persis-12', confirmPassword: 'sama-persis-12' }).newPassword).toContain('berbeda');
  });

  test('kekuatan password', () => {
    expect(passwordStrength('pendek').level).toBe(0);
    expect(passwordStrength('hurufkecilsaja').level).toBe(1);
    expect(passwordStrength('hurufdanangka12').level).toBe(2);
    expect(passwordStrength('Sangat-Kuat-12345').level).toBe(3);
  });
});

describe('validasi laporan dan rute', () => {
  const location = { label: 'Jl. Dipatiukur', coordinate: { latitude: -6.89, longitude: 107.61 } };

  test('laporan memerlukan lokasi, jenis, keparahan, dan deskripsi maksimal 300 karakter', () => {
    expect(validateReport({ location, type: 'flood', severity: 'medium', description: 'Genangan' })).toEqual({});
    expect(Object.keys(validateReport({ location: null, type: 'Banjir', severity: 'x', description: ' ' }))).toEqual(['location', 'type', 'severity', 'description']);
    expect(validateReport({ location, type: 'traffic', severity: 'high', description: 'x'.repeat(301) }).description).toContain('300');
  });

  test('tujuan harus dipilih dan berbeda dari asal', () => {
    expect(validateTrip({ origin: location, destination: { label: '', coordinate: null } }).destination).toContain('Stasiun Bandung');
    expect(validateTrip({ origin: location, destination: location }).destination).toBe('Tujuan harus berbeda dengan titik asal.');
  });

  test('alasan moderasi minimal 5 karakter', () => {
    expect(validateReason('spam')).toBe('Alasan minimal 5 karakter.');
    expect(validateReason('CCTV Dishub: air sudah surut')).toBeNull();
  });

  test('input lari mengikuti batas API', () => {
    expect(validateRunInput({ averageDistanceMeters: 5200, paceMinutesPerKm: 6.2 })).toEqual({});
    expect(Object.keys(validateRunInput({ averageDistanceMeters: 100, paceMinutesPerKm: 2 }))).toEqual(['distance', 'pace']);
  });
});

describe('format tampilan', () => {
  test('angka Indonesia', () => {
    expect(formatRupiah(15000)).toBe('Rp15.000');
    expect(formatDistance(350)).toBe('350 m');
    expect(formatDistance(4200)).toBe('4,2 km');
    expect(formatDuration(1080)).toBe('18 mnt');
    expect(formatDuration(3900)).toBe('1 j 5 mnt');
    expect(formatPace(6.2)).toBe('6:12 /km');
    expect(formatTime(new Date(2026, 11, 4, 7, 5))).toBe('07.05');
  });

  test('kode cuaca WMO', () => {
    expect(describeWeather(3).label).toBe('Berawan');
    expect(describeWeather(61)).toMatchObject({ label: 'Hujan ringan', rain: true });
    expect(describeWeather(null).label).toBe('Tidak diketahui');
  });
});

describe('moderasi dan waktu kartu laporan', () => {
  test('catatan moderasi boleh kosong, paling panjang 500 karakter', () => {
    expect(validateNote('')).toBeNull();
    expect(validateNote('   ')).toBeNull();
    expect(validateNote('x'.repeat(501))).toMatch(/500/);
  });

  test('waktu laporan: jam selama 24 jam, lalu tanggal (dengan tahun bila beda tahun)', () => {
    const now = new Date(2026, 11, 12, 15, 0);
    expect(formatStamp(new Date(2026, 11, 12, 8, 40), now)).toBe('08.40');
    expect(formatStamp(new Date(2026, 11, 11, 16, 0), now)).toBe('16.00');
    expect(formatStamp(new Date(2026, 11, 10, 8, 12), now)).toBe('10 Des');
    expect(formatStamp(new Date(2025, 11, 10, 8, 12), now)).toBe('10 Des 2025');
  });
});
