import { View } from 'react-native';
import { tierLabels } from '../services/ruasAdapter';
import { formatNumber } from '../utils/format';
import { theme } from '../theme';
import { AppText, ProgressBar, layout } from './ui';

/**
 * Progres menuju tingkat berikutnya, dari `progress` di GET /credibility/me. Ambang
 * (laporan terdukung dan rasio terbantah) dikirim server; mobile tidak menyimpan angkanya.
 */
export function TrustProgress({ progress, light = false }) {
  if (!progress) return null;
  const text = light ? '#DDE4FF' : theme.colors.muted;
  const strong = light ? '#FFE49B' : theme.colors.dark;
  const percent = value => `${formatNumber(value * 100, 0)}%`;
  if (!progress.nextLevel) {
    return <View style={{ gap: 4 }}>
      <AppText variant="tinyStrong" color={strong}>Tingkat tertinggi: Terpercaya</AppText>
      <AppText variant="tiny" color={text}>Pertahankan laporan terbantah di bawah {percent(progress.refutedMax)} agar tingkat tidak turun.</AppText>
    </View>;
  }
  if (!progress.certified) {
    return <View style={{ gap: 4 }}>
      <AppText variant="tinyStrong" color={strong}>Menuju {tierLabels[progress.nextLevel]}</AppText>
      <AppText variant="tiny" color={text}>Lulus Sertifikasi Pelapor untuk naik tingkat. Setelah itu, {progress.supportedRequired} laporan terdukung membawa Anda ke Terpercaya.</AppText>
    </View>;
  }
  const over = progress.refutedRatio >= progress.refutedMax;
  return <View style={{ gap: 6 }}>
    <View style={layout.between}>
      <AppText variant="tinyStrong" color={strong}>Menuju {tierLabels[progress.nextLevel]}</AppText>
      <AppText variant="tiny" color={text}>{Math.min(progress.supportedReports, progress.supportedRequired)} dari {progress.supportedRequired} laporan terdukung</AppText>
    </View>
    <ProgressBar value={progress.supportedReports} max={progress.supportedRequired} color={light ? '#7FD4A6' : theme.colors.success} track={light ? 'rgba(255,255,255,0.2)' : theme.colors.border} />
    <AppText variant="tiny" color={over ? (light ? '#FFC2C8' : theme.colors.danger) : text}>
      Laporan terbantah {percent(progress.refutedRatio)}, batasnya di bawah {percent(progress.refutedMax)}
    </AppText>
  </View>;
}
