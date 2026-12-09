import { View } from 'react-native';
import { theme } from '../theme';
import { formatNumber, formatTime, initials, relativeTime } from '../utils/format';
import { tierTones } from '../services/ruasAdapter';
import { AppText, Avatar, Badge, Card, Icon, layout } from './ui';

/**
 * Laporan di dalam satu kejadian. Untuk publik dan USER tanpa identitas pelapor ("Warga n"), kecuali
 * laporan milik sendiri yang ditandai "Anda" (`isMine`); untuk ADMIN server menyertakan `reporter`
 * (nama akun, tingkat, rasio terbantah).
 */
export function IncidentReports({ reports, refutedWarning, renderActions }) {
  if (!reports?.length) return <AppText variant="caption" color={theme.colors.muted}>Belum ada laporan yang bisa ditampilkan.</AppText>;
  return <Card style={{ gap: 0, paddingVertical: 4 }}>{reports.map((report, index) => {
    const reporter = report.reporter;
    const name = reporter ? reporter.displayName || `Akun ${reporter.id.slice(0, 4)}` : report.isMine ? 'Anda' : `Warga ${index + 1}`;
    const risky = reporter && refutedWarning != null && reporter.refutedRatio >= refutedWarning;
    return <View key={report.id} style={[layout.row, { alignItems: 'flex-start', paddingVertical: 12 }, index < reports.length - 1 && { borderBottomWidth: 1, borderBottomColor: theme.colors.border }]}>
      <Avatar label={reporter ? initials(name) : report.isMine ? 'A' : String(index + 1)} size={34} tone={risky ? 'warning' : report.isMine ? 'dark' : 'primary'} />
      <View style={[layout.flex, { gap: 3 }]}>
        <View style={[layout.row, { gap: 6, flexWrap: 'wrap' }]}>
          <AppText variant="label">{name}</AppText>
          {reporter && <Badge tone={tierTones[reporter.level]}>{reporter.levelLabel}</Badge>}
          <AppText variant="tiny" color={theme.colors.muted}>{reporter ? formatTime(report.createdAt) : relativeTime(report.createdAt)}</AppText>
        </View>
        <AppText variant="caption" color={theme.colors.text}>{report.description}</AppText>
        <AppText variant="tiny" color={theme.colors.muted}>Keparahan {report.severityLabel.toLowerCase()}</AppText>
        {reporter && reporter.refutedRatio > 0 && <View style={[layout.row, { gap: 4 }]}>
          <Icon name="alert-triangle" size={12} color={risky ? theme.colors.danger : theme.colors.muted} />
          <AppText variant="tiny" color={risky ? theme.colors.danger : theme.colors.muted}>{formatNumber(reporter.refutedRatio * 100, 0)}% laporannya terbantah</AppText>
        </View>}
        {renderActions?.(report, name)}
      </View>
      {report.hasPhoto && <Icon name="image" size={18} color={theme.colors.muted} />}
    </View>;
  })}</Card>;
}
