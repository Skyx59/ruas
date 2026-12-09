import { Pressable, View } from 'react-native';
import { theme } from '../theme';
import { formatDistance, relativeTime } from '../utils/format';
import { AppText, Badge, Button, Card, Icon, layout } from './ui';

// Satu warna per jenis, dipakai ikon, legenda, dan penanda peta (assets/v3: 5f588 banjir,
// a6fc7 macet, c8678 hambatan): banjir biru air, macet merah, hambatan oranye seperti kerucut jalan.
// Biru air sengaja berbeda dari biru brand, yang dipakai pin titik pilihan.
export const typeVisuals = {
  flood: { icon: 'droplet', color: '#0E6E9E', background: '#E2F2FA', marker: '#1E88C7' },
  traffic: { icon: 'truck', color: theme.colors.danger, background: theme.colors.dangerSoft, marker: '#D95D5E' },
  obstacle: { icon: 'alert-octagon', color: '#C2410C', background: '#FFF0DB', marker: '#E07B1F' },
};

export function TypeIcon({ type, size = 44 }) {
  const visual = typeVisuals[type] || typeVisuals.obstacle;
  return <View style={{ width: size, height: size, borderRadius: Math.round(size * 0.28), backgroundColor: visual.background, alignItems: 'center', justifyContent: 'center' }}><Icon name={visual.icon} size={size * 0.45} color={visual.color} /></View>;
}

export function StatusBadge({ incident }) {
  return <Badge tone={incident.statusTone}>{incident.statusLabel}</Badge>;
}

/** Kartu kejadian di Home "Sekitar Anda": jenis dan status di atas, lokasi dan waktu di bawah. */
export function IncidentCard({ incident, onPress, width = 220 }) {
  return <Pressable accessibilityRole="button" accessibilityLabel={`${incident.typeLabel}, ${incident.statusLabel}`} onPress={onPress}>
    <Card style={{ width, gap: 8, padding: 12 }}>
      <View style={layout.between}>
        <View style={[layout.row, { gap: 8, flexShrink: 1 }]}>
          <TypeIcon type={incident.type} size={30} />
          <AppText variant="label" numberOfLines={1} style={{ flexShrink: 1 }}>{incident.typeLabel} {incident.severityLabel.toLowerCase()}</AppText>
        </View>
        <StatusBadge incident={incident} />
      </View>
      <AppText variant="caption" numberOfLines={1}>{incident.locationLabel || 'Lokasi tanpa nama'}</AppText>
      <AppText variant="tiny" color={theme.colors.muted} numberOfLines={1}>{[incident.distanceMeters != null && formatDistance(incident.distanceMeters), relativeTime(incident.lastActivityAt)].filter(Boolean).join(', ')}</AppText>
    </Card>
  </Pressable>;
}

/** Lembar kejadian di Peta (Figma 02). */
export function IncidentSheet({ incident, onDetail }) {
  return <Card style={{ gap: 10, padding: 14 }}>
    <View style={[layout.row, { alignItems: 'flex-start' }]}>
      <TypeIcon type={incident.type} size={40} />
      <View style={[layout.flex, { gap: 2 }]}>
        <AppText variant="heading" numberOfLines={2}>{incident.typeLabel} {incident.severityLabel.toLowerCase()}</AppText>
        <AppText variant="caption" color={theme.colors.muted} numberOfLines={1}>{incident.locationLabel || 'Lokasi tanpa nama'}</AppText>
      </View>
      <StatusBadge incident={incident} />
    </View>
    <View style={layout.between}>
      <AppText variant="tiny" color={theme.colors.muted} style={layout.flex}>{incident.reportCount} laporan warga, terakhir {relativeTime(incident.lastActivityAt)}</AppText>
      <Button title="Lihat detail" small onPress={onDetail} />
    </View>
  </Card>;
}
