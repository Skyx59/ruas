import { useState } from 'react';
import { Image, Modal, Pressable, View } from 'react-native';
import { ruas } from '../services';
import { theme } from '../theme';
import { formatNumber, formatStamp, initials } from '../utils/format';
import { tierTones } from '../services/ruasAdapter';
import { AppText, Avatar, Badge, Card, Icon, layout } from './ui';

/**
 * Laporan di dalam satu kejadian. Untuk publik dan USER tanpa identitas pelapor ("Warga n"), kecuali
 * laporan milik sendiri yang ditandai "Anda" (`isMine`); untuk ADMIN server menyertakan `reporter`
 * (nama akun, tingkat, rasio terbantah).
 */
/** Foto laporan (P2): thumbnail yang bisa diketuk untuk dilihat penuh. Diambil langsung dari RUAS. */
function PhotoThumb({ reportId }) {
  const [open, setOpen] = useState(false);
  const [failed, setFailed] = useState(false);
  const source = { uri: ruas.reportPhotoUrl(reportId) };
  if (failed) return <Icon name="image" size={18} color={theme.colors.muted} />;
  return <>
    <Pressable accessibilityRole="imagebutton" accessibilityLabel="Lihat foto laporan" onPress={() => setOpen(true)}>
      <Image source={source} onError={() => setFailed(true)} style={{ width: 52, height: 52, borderRadius: 10, backgroundColor: theme.colors.background }} />
    </Pressable>
    <Modal visible={open} transparent animationType="fade" onRequestClose={() => setOpen(false)}>
      <Pressable accessibilityRole="button" accessibilityLabel="Tutup foto" onPress={() => setOpen(false)} style={{ flex: 1, backgroundColor: 'rgba(10,18,40,0.92)', alignItems: 'center', justifyContent: 'center', padding: 16 }}>
        <Image source={source} resizeMode="contain" style={{ width: '100%', height: '80%' }} />
        <AppText variant="tiny" color="#DDE4FF">Ketuk untuk menutup</AppText>
      </Pressable>
    </Modal>
  </>;
}

export function IncidentReports({ reports, refutedWarning, renderActions }) {
  if (!reports?.length) return <AppText variant="caption" color={theme.colors.muted}>Belum ada laporan yang bisa ditampilkan.</AppText>;
  return <Card style={{ gap: 0, paddingVertical: 4 }}>{reports.map((report, index) => {
    const reporter = report.reporter;
    const name = reporter ? reporter.displayName || `Akun ${reporter.id.slice(0, 4)}` : report.isMine ? 'Anda' : `Warga ${index + 1}`;
    const risky = reporter && refutedWarning != null && reporter.refutedRatio >= refutedWarning;
    return <View key={report.id} style={[{ gap: 8, paddingVertical: 12 }, index < reports.length - 1 && { borderBottomWidth: 1, borderBottomColor: theme.colors.border }]}>
      <View style={layout.row}>
        <Avatar label={reporter ? initials(name) : report.isMine ? 'A' : String(index + 1)} size={34} tone={risky ? 'warning' : report.isMine ? 'dark' : 'primary'} />
        <AppText variant="label" numberOfLines={1} style={{ flexShrink: 1 }}>{name}</AppText>
        {reporter && <Badge tone={tierTones[reporter.level]} style={{ alignSelf: 'center' }}>{reporter.levelLabel}</Badge>}
        <AppText variant="tiny" color={theme.colors.muted} style={{ marginLeft: 'auto' }}>{formatStamp(report.createdAt)}</AppText>
      </View>
      <View style={{ gap: 3 }}>
        <AppText variant="caption" color={theme.colors.text}>{report.description}</AppText>
        <AppText variant="tiny" color={theme.colors.muted}>Keparahan {report.severityLabel.toLowerCase()}</AppText>
        {reporter && reporter.refutedRatio > 0 && <View style={[layout.row, { gap: 4 }]}>
          <Icon name="alert-triangle" size={12} color={risky ? theme.colors.danger : theme.colors.muted} />
          <AppText variant="tiny" color={risky ? theme.colors.danger : theme.colors.muted}>{formatNumber(reporter.refutedRatio * 100, 0)}% laporan terbantah</AppText>
        </View>}
        {report.hasPhoto && <View style={{ marginTop: 4 }}><PhotoThumb reportId={report.id} /></View>}
        {renderActions?.(report, name)}
      </View>
    </View>;
  })}</Card>;
}
